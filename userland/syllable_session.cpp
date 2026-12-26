// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_session.h"
#include "caribe_surface.h"
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <atheos/time.h>
#include <util/message.h>
#include <util/messenger.h>
#include <cerrno>
#include <cstdio>
#include <csignal>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

// This process never creates windows, threads or bitmap mappings. Only this
// single-threaded session owner forks. A graphical client supplies a directory,
// never an executable name or a shell command.
namespace {
struct Child {
    const char *name;
    const char *executable;
    pid_t pid=0;
    port_id events=-1;
    bool start(const char *directory=nullptr) {
        if(pid) return false;
        pid_t child=fork();
        if(child<0) { perror("session: fork"); return false; }
        if(!child) {
            char *args[]={const_cast<char*>(executable),const_cast<char*>(directory),nullptr};
            execv(executable,args);
            perror(executable);
            _exit(127);
        }
        pid=child;
        printf("[session] started %s pid=%d\n",name,pid);
        fflush(stdout);
        return true;
    }
    int poll() {
        if(!pid) return 0;
        int status=0;
        pid_t done=waitpid(pid,&status,WNOHANG);
        if(!done || (done<0 && errno==EINTR)) return 0;
        int code=done==pid && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        printf("[session] reaped %s pid=%d exit=%d\n",name,pid,code);
        fflush(stdout);
        pid=0;
        events=-1;
        return code==0 ? 1 : -1;
    }
    bool wait_server() {
        for(int i=0;i<400 && !poll();++i) {
            port_info info{};
            port_id port=get_app_server_port();
            if(port>0) {
                if(get_port_info(port,&info) || info.pi_owner!=pid) return false;
                printf("[session] verified AppServer pid=%d port=%d\n",pid,port);
                fflush(stdout);
                return true;
            }
            usleep(25000);
        }
        return false;
    }
    bool await_exit() {
        for(int i=0;i<200;++i) {
            int result=poll();
            if(result) return result==1;
            usleep(25000);
        }
        fprintf(stderr,"session: timeout stopping %s\n",name);
        kill(pid,SIGKILL);
        while(waitpid(pid,nullptr,0)<0 && errno==EINTR) {}
        pid=0;
        return false;
    }
    bool stop() {
        if(!pid) return true;
        if(events>0) {
            os::Message quit(M_QUIT);
            if(!os::Messenger(events).SendMessage(&quit,static_cast<os::Handler*>(nullptr),200000))
                return await_exit();
        }
        fprintf(stderr,"session: could not stop %s cleanly\n",name);
        kill(pid,SIGTERM);
        await_exit();
        return false;
    }
};
bool directory(const char *path,size_t length) {
    if(length<2 || length>caribe_session::MaxPath || path[0]!='/' ||
       path[length-1] || memchr(path,0,length-1)) return false;
    for(size_t i=0;i<length-1;++i)
        if(static_cast<unsigned char>(path[i])<32 || path[i]==127) return false;
    struct stat st{};
    return !lstat(path,&st) && S_ISDIR(st.st_mode);
}
}
int main(int argc,char **argv) {
    struct stat st{};
    bool with_dock=!stat("/bin/Dock",&st) && S_ISREG(st.st_mode);
    bool once=!with_dock;
    for(int i=1;i<argc;i++) {
        if(!strcmp(argv[i],"--once")) once=true;
        else if(!strcmp(argv[i],"--dock")) with_dock=true;
        else return 1;
    }
    if(get_app_server_port()>0) return 2;
    port_id listener=create_port("caribe-session",8);
    if(listener<=0) return 2;
    char value[16];
    snprintf(value,sizeof(value),"%d",listener);
    caribe_area_request before{};
    if(setenv("CARIBE_SESSION_PORT",value,1) || setenv("HOME","/home/guest",1) ||
       caribe_surface::stats(before)) return 3;
    Child desktop{"Desktop","/bin/Desktop"},dock{"Dock","/bin/Dock"},browser{"FileBrowser","/bin/FileBrowser"};
    Child server{"AppServer","/bin/appserver"};
    bool ok=server.start() && server.wait_server() && desktop.start(),closing=false;
    while(ok && !closing) {
        char bytes[8192];
        uint32 code=0; size_t size=0; CaribePeer peer{};
        if(!caribe_peer_receive(listener,&code,bytes,sizeof(bytes),100000,&size,&peer)) {
            Child *source=peer.pid==desktop.pid ? &desktop : peer.pid==dock.pid ? &dock :
                          peer.pid==browser.pid ? &browser : nullptr;
            if(source && source->pid>0 && !peer.reply) {
                if(code==caribe_session::Ready && !size && peer.events>0 && source->events==-1) {
                    // XNU attests the sending PID and ownership of the event endpoint.
                    source->events=peer.events;
                    printf("[session] registered %s pid=%d\n",source->name,source->pid);
                    fflush(stdout);
                    if(source==&desktop && with_dock) ok=dock.start();
                } else if(source->events>0 && !peer.events && source!=&browser) {
                    if(code==caribe_session::Open && !browser.pid && directory(bytes,size))
                        ok=browser.start(bytes);
                    if(code==caribe_session::Logout && !size) closing=true;
                }
            }
        } else if(errno!=EINTR && errno!=ETIMEDOUT && errno!=EAGAIN) {
            perror("session: receive"); ok=false;
        }
        int result=browser.poll();
        if(result<0 || desktop.poll() || dock.poll() || server.poll()) ok=false;
        if(result==1 && once) closing=true;
    }
    if(!browser.stop()) ok=false;
    if(!dock.stop()) ok=false;
    if(!desktop.stop()) ok=false;
    if(server.pid) {
        if(kill(server.pid,SIGTERM) || !server.await_exit()) ok=false;
    }
    if(get_app_server_port()>0) ok=false;
    if(delete_port(listener)) ok=false;
    caribe_area_request after{};
    if(caribe_surface::stats(after) || after.views!=before.views || after.pages!=before.pages ||
       after.objects!=before.objects) ok=false;
    if(ok) puts("[session] all clients reaped, shared areas back to baseline PASS");
    return ok ? 0 : 4;
}
