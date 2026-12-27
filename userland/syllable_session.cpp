// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_session.h"
#include "caribe_document.h"
#include "caribe_logout.h"
#include "caribe_workfile.h"
#include "caribe_tasks.h"
#include "caribe_preferences.h"
#include "caribe_wallpaper.h"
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
#include <uapi/caribe_ipc.h>
#include <uapi/caribe_sync.h>
#include <uapi/caribe_thread.h>
#include <unistd.h>

// This process never creates windows, threads or bitmap mappings. Only this
// single-threaded session owner launches GUI clients. A client supplies a path,
// never an executable name or a shell command.
namespace {
struct Resources {
    unsigned ports=0,messages=0,semaphores=0,objects=0,views=0;
    unsigned portLimit=0,syncLimit=0,objectLimit=0,viewLimit=0;
    static int query(uint32_t number,void *request) {
        register uintptr_t a0 asm("a0")=uintptr_t(request);
        register uintptr_t a7 asm("a7")=number;
        asm volatile("ecall" : "+r"(a0) : "r"(a7) : "a1","memory");
        return int32_t(a0);
    }
    bool sample() {
        caribe_ipc_request ipc{};
        ipc.abi=CARIBE_IPC_ABI; ipc.operation=CARIBE_IPC_STATS;
        caribe_sync_request sync{};
        sync.abi=CARIBE_SYNC_ABI; sync.operation=CARIBE_SYNC_STATS;
        if(query(CARIBE_THREAD_IPC_ECALL,&ipc) || query(CARIBE_THREAD_SYNC_ECALL,&sync)) return false;
        if(ipc.ports>ports) ports=ipc.ports;
        if(ipc.messages>messages) messages=ipc.messages;
        if(sync.live>semaphores) semaphores=sync.live;
        caribe_area_request areas{};
        if(caribe_surface::stats(areas)) return false;
        // Older self-images return zero in the new STATS output fields.
        portLimit=ipc.queued ? ipc.queued : CARIBE_IPC_MAX_PORTS;
        syncLimit=sync.units ? sync.units : CARIBE_SYNC_MAX_OBJECTS;
        objectLimit=areas.id ? areas.id : CARIBE_AREA_MAX_OBJECTS;
        viewLimit=areas.source ? areas.source : CARIBE_AREA_MAX_VIEWS;
        if(areas.objects>objects) objects=areas.objects;
        if(areas.views>views) views=areas.views;
        return ports<=portLimit && messages<=CARIBE_IPC_MAX_MESSAGES && semaphores<=syncLimit &&
               objects<=objectLimit && views<=viewLimit;
    }
    void show(const char *label) const {
        caribe_session::record("[session] %s ports=%u/%u messages=%u/%u sync=%u/%u objects=%u views=%u\n",label,ports,
               portLimit,messages,CARIBE_IPC_MAX_MESSAGES,semaphores,syncLimit,objects,views);
        fflush(stdout);
    }
};
struct Child {
    const char *name;
    const char *executable;
    pid_t pid=0;
    port_id events=-1;
    bool pending() const { return pid>0 && events<0; }
    bool start(const char *argument=nullptr) {
        if(pid) return false;
        pid_t child=fork();
        if(child<0) { perror("session: fork"); return false; }
        if(!child) {
            char *args[]={const_cast<char*>(executable),const_cast<char*>(argument),nullptr};
            execv(executable,args);
            perror(executable);
            _exit(127);
        }
        pid=child;
        caribe_session::record("[session] started %s pid=%d\n",name,pid);
        fflush(stdout);
        return true;
    }
    int poll() {
        if(!pid) return 0;
        int status=0;
        pid_t done=waitpid(pid,&status,WNOHANG);
        if(!done || (done<0 && errno==EINTR)) return 0;
        int code=done==pid && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        caribe_session::record("[session] reaped %s pid=%d exit=%d\n",name,pid,code);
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
                caribe_session::record("[session] verified AppServer pid=%d port=%d\n",pid,port);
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
            if(!os::Messenger(events).SendMessage(&quit,static_cast<os::Handler*>(nullptr),200000)) {
                caribe_session::record("[session] stop %s pid=%d via M_QUIT\n",name,pid);
                fflush(stdout);
                return await_exit();
            }
        }
        fprintf(stderr,"session: could not stop %s cleanly\n",name);
        kill(pid,SIGTERM);
        await_exit();
        return false;
    }
};

// Session settings are committed only after both the Desktop and AppServer
// acknowledge their own state. Coalesce clicks while the PNG is being decoded.
struct Preferences {
    enum Stage { Idle,Initial,Desktop,Server } stage=Idle;
    bigtime_t deadline=0;
    caribe_preferences::Settings current,request,next;
    bool queued=false;
    bool busy() const { return stage!=Idle; }
    void reset() { stage=Idle; queued=false; }
    void fail() {
        caribe_session::record("[prefs] transaction failed stage=%d\n",int(stage));
        reset();
    }
    bool query(port_id listener,bool initial) {
        const int32 token=initial ? caribe_preferences::ReadRaise : 1+request.raise;
        stage=initial ? Initial : Server;
        deadline=get_system_time()+3000000;
        return !caribe_peer_send(get_app_server_port(),caribe_preferences::Raise,&token,
                                 sizeof(token),200000,listener,0);
    }
    bool start(port_id desktop) {
        request=next;
        queued=false;
        stage=Desktop;
        deadline=get_system_time()+4000000;
        char encoded[5];
        request.encode(encoded);
        os::Message change(caribe_preferences::Apply);
        return !change.AddString("options",encoded) &&
               !os::Messenger(desktop).SendMessage(&change,static_cast<os::Handler*>(nullptr),200000);
    }
    void submit(const void *data,size_t bytes,port_id desktop) {
        if(!next.read(data,bytes)) return;
        if(busy()) queued=true;
        else if(!start(desktop)) fail();
    }
    void applied(const void *data,size_t bytes,port_id listener) {
        if(stage!=Desktop) return;
        caribe_preferences::Settings actual;
        if(!actual.read(data,bytes) || actual.single!=request.single ||
           actual.shadow!=request.shadow || actual.raise!=request.raise ||
           (actual.picture && actual.picture!=request.picture)) { fail(); return; }
        // The image loader can fall back to the plain background.
        request=actual;
        if(!query(listener,false)) fail();
    }
    void report(const void *data,size_t bytes,port_id desktop) {
        if(stage!=Server && stage!=Initial) return;
        int32 value;
        if(bytes!=sizeof(value)) return;
        memcpy(&value,data,bytes);
        if(value!=0 && value!=1) return;
        if(stage==Initial) current.raise=value;
        else {
            if(value!=request.raise) { fail(); return; }
            current=request;
        }
        char encoded[5];
        current.encode(encoded);
        caribe_session::record("[prefs] %s options=%s\n",stage==Initial ? "initial" : "committed",encoded);
        stage=Idle;
        if(queued && !start(desktop)) fail();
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
    bool once=false;
    for(int i=1;i<argc;i++) {
        if(!strcmp(argv[i],"--once")) once=true;
        else if(!strcmp(argv[i],"--dock")) with_dock=true;
        else return 1;
    }
    if(get_app_server_port()>0) return 2;
    once=once || !with_dock;
    const bool composed=caribe_session::compose();
    caribe_area_request private_start{};
    if(composed && (caribe_surface::backbuffer_stats(private_start) ||
                    private_start.views || private_start.objects || private_start.pages ||
                    private_start.allocations!=private_start.frees)) {
        caribe_session::record("[buffer] private pool unavailable or busy\n");
        return 2;
    }
    Resources initial,peak,final;
    if(!initial.sample()) return 2;
    caribe_session::record("[session] capacity ports=%u sync=%u objects=%u views=%u\n",
           initial.portLimit,initial.syncLimit,initial.objectLimit,initial.viewLimit);
    initial.show("baseline");
    port_id listener=create_port("caribe-session",8);
    if(listener<=0) return 2;
    char value[16];
    snprintf(value,sizeof(value),"%d",listener);
    caribe_area_request before{};
    if(setenv("CARIBE_SESSION_PORT",value,1) || setenv("HOME","/home/guest",1) ||
       caribe_surface::stats(before)) return 3;
    Child desktop{"Desktop","/bin/Desktop"},dock{"Dock","/bin/Dock"},browser{"FileBrowser","/bin/FileBrowser"};
    Child prefs{"DesktopPrefs","/bin/DesktopPrefs"};
    Preferences options;
    const bool has_prefs=caribe_wallpaper::enabled() && !stat(prefs.executable,&st) && S_ISREG(st.st_mode);
    if(caribe_wallpaper::enabled() && (!has_prefs || !with_dock || !composed)) return 3;
    Child about{"About","/bin/About"};
    Child terminal{"Terminal","/bin/Terminal"};
    Child editor{"AEdit","/bin/AEdit"};
    struct stat image{};
    const bool has_terminal=with_dock && !stat(terminal.executable,&image) && S_ISREG(image.st_mode);
    const bool has_editor=with_dock && !stat(editor.executable,&image) && S_ISREG(image.st_mode);
    if(has_editor && setenv("CARIBE_STUDIO","1",1)) return 3;
    Child server{"AppServer","/bin/appserver"};
    bool ok=server.start() && server.wait_server() && (with_dock ? dock.start() : desktop.start());
    bigtime_t stop_deadline=0;
    const bool protect_edits=has_editor && caribe_work::available();
    const char *spaces=getenv("CARIBE_DOCK_SWITCHER");
    auto reveal=[&](const Child &child) {
        if(!spaces || strcmp(spaces,"1") || child.pid<=0 || child.pending()) return;
        const int32 pid=child.pid;
        if(caribe_peer_send(get_app_server_port(),caribe_tasks::Reveal,&pid,sizeof(pid),
                            200000,listener,0))
            caribe_session::record("[session] reveal deferred pid=%d\n",int(pid));
    };
    caribe_logout::Review review;
    while(ok) {
        review.expire(editor.pid);
        if(options.busy() && get_system_time()>=options.deadline) {
            const bool startup=options.stage==Preferences::Initial;
            options.fail();
            if(startup) { ok=false; break; }
        }
        // An exec can still be registering its Application port when Logout
        // arrives. Accept registrations, but no more launches, during the drain.
        if(stop_deadline) {
            if(!desktop.pending() && !dock.pending() && !browser.pending() && !about.pending() &&
               !terminal.pending() && !editor.pending() && !prefs.pending() && !options.busy()) break;
            if(get_system_time()>=stop_deadline) {
                fprintf(stderr,"session: application registration timeout\n");
                ok=false;
                break;
            }
        }
        auto last=peak;
        if(!peak.sample()) { ok=false; break; }
        if(last.ports!=peak.ports || last.messages!=peak.messages || last.semaphores!=peak.semaphores ||
           last.objects!=peak.objects || last.views!=peak.views)
            peak.show("sampled-high");
        char bytes[8192];
        uint32 code=0; size_t size=0; CaribePeer peer{};
        if(!caribe_peer_receive(listener,&code,bytes,sizeof(bytes),100000,&size,&peer)) {
            if(has_prefs && peer.pid==server.pid && !peer.events && !peer.reply &&
               code==caribe_preferences::Report) {
                const bool startup=options.stage==Preferences::Initial;
                options.report(bytes,size,desktop.events);
                if(startup && !options.busy() && !stop_deadline) ok=desktop.start();
            }
            Child *source=peer.pid==desktop.pid ? &desktop : peer.pid==dock.pid ? &dock :
                          peer.pid==browser.pid ? &browser : peer.pid==about.pid ? &about :
                          peer.pid==terminal.pid ? &terminal : peer.pid==editor.pid ? &editor :
                          peer.pid==prefs.pid ? &prefs : nullptr;
            if(source && source->pid>0 && !peer.reply) {
                if(code==caribe_session::Ready && !size && peer.events>0 && source->events==-1) {
                    // XNU attests the sending PID and ownership of the event endpoint.
                    source->events=peer.events;
                    caribe_session::record("[session] registered %s pid=%d\n",source->name,source->pid);
                    fflush(stdout);
                    if(source==&dock) {
                        const char *tasks=getenv("CARIBE_DOCK_TASKS");
                        if(!tasks || strcmp(tasks,"0")) {
                            // Only the supervisor can attest this live listener as its own.
                            const int32 pid=dock.pid;
                            ok=!caribe_peer_send(get_app_server_port(),caribe_tasks::Attach,
                                                  &pid,sizeof(pid),200000,listener,0);
                        }
                        if(ok) ok=has_prefs ? options.query(listener,true) : desktop.start();
                    } else if(source==&desktop && has_terminal && !stop_deadline && !terminal.pid) {
                        ok=terminal.start();
                    } else if(protect_edits && (source==&browser || source==&editor)) {
                        const int32 pid=source->pid;
                        const uint32 role=source==&browser ? caribe_tasks::BindBrowser : caribe_tasks::BindEditor;
                        ok=!caribe_peer_send(get_app_server_port(),role,&pid,sizeof(pid),200000,listener,0);
                    }
                } else if(has_prefs && source->events>0 && !peer.events && source==&desktop &&
                          code==caribe_preferences::Applied) {
                    options.applied(bytes,size,listener);
                } else if(has_prefs && !stop_deadline && source->events>0 && !peer.events &&
                          source==&desktop && code==caribe_preferences::Open && !size) {
                    if(prefs.pid) reveal(prefs);
                    else if(!options.busy()) {
                        char option[5];
                        options.current.encode(option);
                        ok=prefs.start(option);
                    }
                } else if(has_prefs && !stop_deadline && source->events>0 && !peer.events &&
                          source==&prefs && code==caribe_preferences::Apply && desktop.events>0) {
                    options.submit(bytes,size,desktop.events);
                } else if(!stop_deadline && source==&editor && source->events>0 && !peer.events) {
                    const auto decision=review.accept(peer.pid,code,bytes,size);
                    if(decision==caribe_logout::Review::Cancel) reveal(editor);
                    if(decision==caribe_logout::Review::Approve) {
                        ok=editor.stop();
                        if(ok) stop_deadline=get_system_time()+5000000;
                    }
                } else if(!stop_deadline && source->events>0 && !peer.events &&
                          code==caribe_session::Edit && has_editor && !editor.pid) {
                    if(source==&dock && !size) ok=editor.start();
                    if(source==&browser && size) {
                        static caribe_document::Buffer document;
                        if(caribe_document::load(bytes,size,document)>=0) ok=editor.start(bytes);
                        else puts("[session] declined unsupported document");
                    }
                } else if(!stop_deadline && source->events>0 && !peer.events && (source==&desktop || source==&dock)) {
                    if(source==&dock) {
                        if(code==caribe_session::Open && directory(bytes,size)) reveal(browser);
                        if(!size && code==caribe_session::About) reveal(about);
                        if(!size && code==caribe_session::Terminal) reveal(terminal);
                        if(!size && code==caribe_session::Edit) reveal(editor);
                    }
                    if(code==caribe_session::Open && !browser.pid && directory(bytes,size))
                        ok=browser.start(bytes);
                    if(source==&dock && code==caribe_session::About && !size && !about.pid)
                        ok=about.start("--session");
                    if(source==&dock && code==caribe_session::Terminal && !size && has_terminal && !terminal.pid)
                        ok=terminal.start();
                    if(source==&dock && code==caribe_session::Logout && !size) {
                        caribe_session::record("[session] logout requested by Dock pid=%d\n",source->pid);
                        fflush(stdout);
                        if(protect_edits && editor.pid) review.begin(editor.pid,editor.events);
                        else stop_deadline=get_system_time()+5000000;
                    }
                }
            }
        } else if(errno!=EINTR && errno!=ETIMEDOUT && errno!=EAGAIN) {
            perror("session: receive"); ok=false;
        }
        int result=browser.poll();
        if(result<0 || about.poll()<0 || terminal.poll()<0 || editor.poll()<0 || prefs.poll()<0 ||
           desktop.poll() || dock.poll() || server.poll()) ok=false;
        if(result==1 && once) stop_deadline=get_system_time()+5000000;
    }
    if(!prefs.stop()) ok=false;
    if(!editor.stop()) ok=false;
    if(!terminal.stop()) ok=false;
    if(!browser.stop()) ok=false;
    if(!about.stop()) ok=false;
    if(!desktop.stop()) ok=false;
    if(!dock.stop()) ok=false;
    if(server.pid) {
        if(kill(server.pid,SIGTERM)) ok=false;
        if(!server.await_exit()) ok=false;
    }
    if(get_app_server_port()>0) ok=false;
    if(delete_port(listener)) ok=false;
    if(!final.sample() || final.ports!=initial.ports || final.messages!=initial.messages ||
       final.semaphores!=initial.semaphores) ok=false;
    final.show("final");
    caribe_area_request after{};
    if(caribe_surface::stats(after) || after.views!=before.views || after.pages!=before.pages ||
       after.objects!=before.objects) ok=false;
    if(composed) {
        caribe_area_request last{};
        if(caribe_surface::backbuffer_stats(last)) return 4;
        const uint32_t allocated=last.allocations-private_start.allocations;
        const uint32_t released=last.frees-private_start.frees;
        caribe_session::record("[buffer] allocated=%u released=%u objects=%u views=%u pages=%u\n",
                               allocated,released,last.objects,last.views,last.pages);
        if(!allocated || allocated!=released || last.objects || last.views || last.pages) ok=false;
    }
    if(ok) puts("[session] all clients reaped, shared areas back to baseline PASS");
    return ok ? 0 : 4;
}
