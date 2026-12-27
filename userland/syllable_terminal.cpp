// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
// Application/controller bridge. The separate upstream aterm units are GPL.
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <gui/window.h>
#include <util/application.h>
#include <util/message.h>
#include <algorithm>
#include <atomic>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <stdexcept>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>
#include "tview.h"
#include "cxx_context.h"
#include "caribe_font_wire.h"
#include "caribe_session.h"
#include "thread_runtime.h"
#include "looper_runtime.h"

namespace {
constexpr uint32 output=0x41544f55, repaint=0x41545054;
constexpr int pump=1;
constexpr unsigned capacity=1024;
std::atomic<unsigned> sent{},queued{},received{},paints{};
caribe_context_mutex size_lock{};
winsize size_request{};
static_assert(sizeof(winsize)==8);
std::atomic<bool> failed{},closed{};
char keys[capacity],chunk[512];
static_assert(std::atomic<unsigned>::is_always_lock_free);

class Shell {
    int master_=-1;
    int pid_=0,status_=0;
public:
    int master() const {return master_;}
    int pid() const {return pid_;}
    void start() {
        // Only fork before building any Application, area or native worker.
        master_=posix_openpt(O_RDWR|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);
        char name[32];
        if(master_<0 || grantpt(master_) || unlockpt(master_) || ptsname_r(master_,name,sizeof(name)))
            throw std::runtime_error("PTY master");
        int slave=open(name,O_RDWR|O_NOCTTY);
        if(slave<3) throw std::runtime_error("PTY slave");
        pid_=fork();
        if(!pid_) {
            close(master_);
            if(setsid()<0 || ioctl(slave,TIOCSCTTY,0) || tcsetpgrp(slave,getpgrp())) _exit(116);
            for(int i=0;i<3;++i) if(dup2(slave,i)!=i) _exit(117);
            close(slave);
            if(setenv("PS1","CaribeOS:\\w$ ",1) || setenv("TERM","vt100",1) ||
               setenv("HISTFILE","/dev/null",1) || setenv("LC_ALL","C",1)) _exit(118);
            unsetenv("CARIBE_SESSION_PORT");
            unsetenv("CARIBE_TERMINAL_VERIFY");
            unsetenv("CARIBE_DOCK_TASKS");
            unsetenv("CARIBE_DOCK_CLOCK");
            unsetenv("CARIBE_DOCK_SWITCHER");
            char cwd[256];
            if(chdir("/home/guest") || !getcwd(cwd,sizeof(cwd)) ||
               strcmp(cwd,"/home/guest") || setenv("PWD",cwd,1)) _exit(118);
            execl("/bin/bash","bash","--noprofile","--norc","-i",(char*)nullptr);
            _exit(119);
        }
        close(slave);
        if(pid_<0) throw std::runtime_error("fork Bash");
    }
    bool reap() {
        if(pid_<=0) return true;
        int done=waitpid(pid_,&status_,WNOHANG);
        if(!done || (done<0 && errno==EINTR)) return false;
        if(done!=pid_) { failed=true; return false; }
        caribe_session::record("[Terminal] reaped Bash pid=%d exit=%d signal=%d\n",pid_,
               WIFEXITED(status_)?WEXITSTATUS(status_):-1,WIFSIGNALED(status_)?WTERMSIG(status_):0);
        fflush(stdout);
        if(WIFEXITED(status_) && WEXITSTATUS(status_)>=116 && WEXITSTATUS(status_)<=119 && !paints) failed=true;
        pid_=0;
        return true;
    }
    void stop() {
        if(master_>=0) { close(master_); master_=-1; }
        for(int i=0;i<100 && !reap();++i) usleep(20000);
        if(pid_>0) {
            failed=true;
            kill(pid_,SIGKILL);
            while(waitpid(pid_,nullptr,0)<0 && errno==EINTR) {}
            pid_=0;
        }
    }
    ~Shell() {stop();}
};

// The controller publishes at most one PTY chunk at a time. Window messages
// carry notifications only, never host pointers or arbitrary shell commands.
class Screen final : public TermView {
    bool scheduled_=false;
    Rect damage_;
public:
    Screen(Rect r,TermSettings *s):TermView(r,s,"terminal",CF_FOLLOW_ALL,WID_WILL_DRAW) {}
    void Paint(const Rect &rect) override {
        // Large ANSI runs can exceed one WR_RENDER packet. Queue a redraw
        // outside the paint ticket so BEGIN/END remain paired in the packet.
        if(!scheduled_) {
            damage_=rect;
            scheduled_=true;
            if(GetWindow()->PostMessage(repaint,GetWindow())) failed=true;
        } else {
            damage_.top=std::min(damage_.top,rect.top);
            damage_.bottom=std::max(damage_.bottom,rect.bottom);
        }
    }
    void draw() {
        if(!scheduled_) return;
        scheduled_=false;
        TermView::Paint(damage_);
        ++paints;
    }
};

class TerminalWindow final : public Window {
    Screen *screen_;
public:
    TerminalWindow(TermSettings *settings):
        Window(caribe_session::studio() ? Rect(264,66,775,417) : Rect(144,119,655,470),
               "aterm","Terminal",WND_SINGLEBUFFER) {
        SetSizeLimits(Point(240,100),Point(800,600));
        screen_=new Screen(GetBounds(),settings);
        AddChild(screen_);
        SetFocusChild(screen_);
    }
    void HandleMessage(Message *message) override {
        if(message->GetCode()==output) {
            unsigned n=received.load(std::memory_order_acquire);
            if(!n) return;
            screen_->Write(chunk,int(n));
            screen_->Flush();
            received.store(0,std::memory_order_release);
        } else if(message->GetCode()==repaint) screen_->draw();
        else Window::HandleMessage(message);
    }
    bool OkToQuit() override {
        if(!closed.exchange(true)) Application::GetInstance()->PostMessage(M_QUIT);
        return false;
    }
};

class Terminal final : public Application {
    Shell &shell_;
    TerminalWindow *window_=nullptr;
    winsize geometry_{};
    bool checked_=false,ending_=false;
    unsigned carry_=0;
    char bytes_[sizeof(chunk)]{};
    void finish(const char *reason=nullptr) {
        if(ending_) return;
        ending_=true;
        if(reason) { failed=true; fprintf(stderr,"[Terminal] failure: %s errno=%d\n",reason,errno); }
        RemoveTimer(this,pump);
        PostMessage(M_QUIT);
    }
    void read_output() {
        if(received.load(std::memory_order_acquire)) return;
        ssize_t n=read(shell_.master(),bytes_+carry_,sizeof(bytes_)-carry_);
        if(n<0 && (errno==EINTR || errno==EAGAIN)) return;
        if(n<0 && errno!=EIO) { finish("slave read"); return; }
        if(!n || n<0) {
            if(shell_.reap()) finish();
            return;
        }
        if(!checked_) {
            int pid=shell_.pid();
            if(tcgetsid(shell_.master())!=pid || tcgetpgrp(shell_.master())!=pid) {
                finish("controlling session"); return;
            }
            checked_=true;
            caribe_session::record("[Terminal] PTY master child=%d sid=pgid=child\n",pid);
            fflush(stdout);
        }
        // The PTY is a byte stream. Never feed a truncated UTF-8 character
        // to the original TermView. Retain at most three bytes across reads.
        unsigned end=carry_+unsigned(n),pos=0;
        while(pos<end) {
            auto p=reinterpret_cast<const uint8_t *>(bytes_+pos);
            unsigned c=p[0],len=c<128?1:c<224?2:c<240?3:4;
            if(c==127 || (c>=128 && c<194) || c>244) { bytes_[pos++]='?'; continue; }
            if(end-pos<len) break;
            if(!caribe_width::utf8(p,len) || (c==194 && p[1]<160)) { bytes_[pos++]='?'; continue; }
            pos+=len;
        }
        carry_=end-pos;
        if(!pos) return;
        memcpy(chunk,bytes_,pos);
        memmove(bytes_,bytes_+pos,carry_);
        received.store(pos,std::memory_order_release);
        if(window_->PostMessage(output,window_)) finish("window delivery");
    }
public:
    explicit Terminal(Shell &s):Application("application/caribe-terminal"),shell_(s) {}
    void attach(TerminalWindow *win) {
        window_=win;
        AddTimer(this,pump,16000,false);
    }
    void TimerTick(int id) override {
        if(id!=pump || ending_ || closed) return;
        caribe_looper_flush_debug();
        if(failed) { finish("worker"); return; }
        caribe_context_lock(&size_lock);
        const winsize size=size_request;
        caribe_context_unlock(&size_lock);
        if(size.ws_col && memcmp(&geometry_,&size,sizeof(size))) {
            if(ioctl(shell_.master(),TIOCSWINSZ,&size)) { finish("TIOCSWINSZ"); return; }
            winsize readback{};
            if(ioctl(shell_.master(),TIOCGWINSZ,&readback) || memcmp(&size,&readback,sizeof(size))) {
                finish("PTY geometry mismatch"); return;
            }
            geometry_=readback;
            caribe_session::record("[Terminal] TermView columns=%u rows=%u\n",size.ws_col,size.ws_row);
            caribe_session::record("[Terminal] PTY geometry owner=%d cells=%ux%u pixels=%ux%u readback=1\n",
                                   int(getpid()),readback.ws_col,readback.ws_row,
                                   readback.ws_xpixel,readback.ws_ypixel);
            fflush(stdout);
        }
        unsigned start=sent.load(std::memory_order_relaxed),offset=start%capacity;
        unsigned limit=queued.load(std::memory_order_acquire)-start;
        if(limit>capacity-offset) limit=capacity-offset;
        if(limit) {
            ssize_t done=write(shell_.master(),keys+offset,limit);
            if(done>0) sent.store(start+unsigned(done),std::memory_order_release);
            else if(done<0 && errno!=EAGAIN && errno!=EINTR && errno!=EIO) { finish("keyboard"); return; }
        }
        read_output();
    }
};
}

void caribe_terminal_size(int cols,int rows,int width,int height) {
    if(cols<10 || cols>128 || rows<2 || rows>64 || width<1 || width>65535 ||
       height<1 || height>65535) return;
    // Window and controller cannot exchange a 64-bit winsize atomically on RV32.
    caribe_context_lock(&size_lock);
    size_request={static_cast<unsigned short>(rows),static_cast<unsigned short>(cols),
                  static_cast<unsigned short>(width),static_cast<unsigned short>(height)};
    caribe_context_unlock(&size_lock);
}

void caribe_terminal_key(const char *bytes,int count) {
    unsigned next=queued.load(std::memory_order_relaxed);
    unsigned pending=next-sent.load(std::memory_order_acquire);
    if(count<1 || unsigned(count)>capacity-pending) { failed=true; return; }
    for(int i=0;i<count;i++) keys[(next+i)%capacity]=bytes[i];
    queued.store(next+unsigned(count),std::memory_order_release);
}

const char *caribe_terminal_paste(const char *text) {
    // Readline in the C locale can interpret high bytes as Meta commands.
    // Validate a whole line before making any part visible to the PTY pump.
    const size_t n=strlen(text);
    if(!n) return "Terminal : Clipboard empty";
    if(n>capacity/2) {
        caribe_syllable_debug("[Terminal] paste rejected length=%u\n",unsigned(n));
        return "Terminal : Paste limit is 512 bytes";
    }
    for(size_t i=0;i<n;++i) {
        const unsigned char c=text[i];
        if(c<32 || c>126) {
            caribe_syllable_debug("[Terminal] paste rejected non-printable\n");
            return "Terminal : Paste one printable ASCII line";
        }
    }
    // The window thread is the sole producer. Leave room for keyboard input.
    const unsigned pending=queued.load(std::memory_order_relaxed)-sent.load(std::memory_order_acquire);
    if(pending>capacity-64-n) return "Terminal : Input queue busy";
    caribe_terminal_key(text,int(n));
    caribe_syllable_debug("[Terminal] paste queued bytes=%u\n",unsigned(n));
    return nullptr;
}

int main() try {
    Shell shell;
    shell.start();
    TermSettings settings;
    std::unique_ptr<Terminal> app(new Terminal(shell));
    auto *win=new TerminalWindow(&settings);
    win->Show();
    win->MakeFocus();
    app->attach(win);
    if(caribe_session::listener()>0) caribe_session::ready(app->GetMsgPort());
    caribe_session::record("[Terminal] controller=%d worker=%d shell=%d\n",int(getpid()),int(win->GetThread()),shell.pid());
    fflush(stdout);
    app.release()->Run();
    shell.stop();
    caribe_looper_flush_debug();
    if(Application::GetInstance() || caribe_syllable_threads_shutdown() || failed || !paints) return 3;
    caribe_session::record("[Terminal] window worker joined paints=%u keys=%u closed=%d PASS\n",paints.load(),sent.load(),int(closed));
    return 0;
} catch(const std::exception &e) {
    fprintf(stderr,"[Terminal] %s errno=%d\n",e.what(),errno);
    return 2;
}
