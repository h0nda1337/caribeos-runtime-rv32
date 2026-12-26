// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <atheos/threads.h>
#include <gui/font.h>
#include <gui/stringview.h>
#include <gui/window.h>
#include <util/application.h>
#include <util/message.h>
#include <sys/utsname.h>
#include <atomic>
#include <cstdio>
#include <memory>
#include <stdexcept>
#include <unistd.h>
#include "thread_runtime.h"
#include "looper_runtime.h"
#ifdef CARIBE_SYLLABLE_DESKTOP
#include "caribe_session.h"
#endif

using namespace os;
namespace {
constexpr uint32 painted=0x434c4142;
bool trace=false, verify=false;
std::atomic<int> close_requests{0},detaches{0};
int receipts=0;

class AboutApp final : public Application {
public:
    AboutApp() : Application("application/caribe-about") {}
    void HandleMessage(Message *msg) override {
        if (msg->GetCode()!=painted) { Application::HandleMessage(msg); return; }
        int32 tid,epoch;
        if (msg->FindInt32("thread",&tid) || msg->FindInt32("epoch",&epoch) || epoch!=receipts) return;
        ++receipts;
        printf("[syllable-label] paint=%d epoch=%d\n",tid,epoch); fflush(stdout);
    }
};
class AboutWindow final : public Window {
public:
    AboutWindow() : Window(Rect(144,128,491,289),"about","Acerca de CaribeOS",WND_SINGLEBUFFER) {}
    bool OkToQuit() override {
        ++close_requests;
        Application::GetInstance()->PostMessage(M_QUIT);
        return false; // The application's controller joins the window worker during shutdown.
    }
};
class SystemDetail final : public StringView {
public:
    SystemDetail(const String &version,const String &machine)
        : StringView(Rect(0,93,347,161),"system-detail",version,DTF_CENTER),
          version_(version),machine_(machine) {}
    void MouseDown(const Point &,uint32 button) override {
        if (button==1) { ++epoch_; SetString((epoch_&1) ? machine_ : version_); }
    }
    void Paint(const Rect &damage) override {
        StringView::Paint(damage);
        if (!trace || reported_==epoch_) return;
        Message *current=GetWindow()->GetCurrentMessage();
        if (!current || current->GetCode()!=M_PAINT) return;
        Message msg(painted);
        if (!msg.AddInt32("thread",get_thread_id(nullptr)) && !msg.AddInt32("epoch",epoch_) &&
            !Application::GetInstance()->PostMessage(&msg,Application::GetInstance())) reported_=epoch_;
    }
    void DetachedFromWindow() override { ++detaches; StringView::DetachedFromWindow(); }
private:
    String version_,machine_;
    uint32 epoch_=0,reported_=~0U;
};
void add_label(Window &window,std::unique_ptr<StringView> label,float points,Color32_s fg,Color32_s bg) {
    if (!label->GetFont() || label->GetFont()->SetProperties(points)) throw std::runtime_error("label font");
    auto *v=label.get();
    window.AddChild(v); label.release();
    v->SetFgColor(fg); v->SetBgColor(bg); v->Flush();
}
int run() {
    utsname info{};
    if (uname(&info)) return 1;
    std::unique_ptr<AboutApp> app(new AboutApp);
    port_info server{};
    if (get_port_info(app->GetServerPort(),&server)) return 2;
    auto *win=new AboutWindow;
    port_id events=win->GetMsgPort();
    auto label=[](Rect r,const char *name,const String &value) {
        return std::unique_ptr<StringView>(new StringView(r,name,value,DTF_CENTER));
    };
    add_label(*win,label(Rect(0,0,347,54),"brand","CaribeOS"),21,
              Color32_s(255,255,255),Color32_s(24,87,101));
    add_label(*win,label(Rect(0,55,347,92),"display","Syllable AppServer"),13,
              Color32_s(44,53,59),Color32_s(233,238,240));
    String version=String(u8"Versi\u00f3n: ")+info.version, machine=String("CPU: ")+info.machine;
    std::unique_ptr<StringView> detail(new SystemDetail(version,machine));
    add_label(*win,std::move(detail),12,Color32_s(17,81,91),Color32_s(248,250,247));
    win->Show();
    const auto worker=win->GetThread();
    bool supervised=false;
#ifdef CARIBE_SYLLABLE_DESKTOP
    if(caribe_session::listener()>0) {
        caribe_session::ready(app->GetMsgPort());
        supervised=true;
    }
#endif
    if (trace) {
        printf("[syllable-label] client=%d server=%d worker=%d machine=%s\n",
               int(getpid()),int(server.pi_owner),int(worker),info.machine); fflush(stdout);
    }
    app.release()->Run(); // Run owns the Application.
    caribe_looper_flush_debug();
    port_info gone{};
    int clicks=close_requests.load();
    if (Application::GetInstance() || (clicks!=1 && !(supervised && !clicks)) || detaches!=1 ||
        get_port_info(events,&gone)!=-1 || errno!=ENOENT || caribe_syllable_threads_shutdown()) return 3;
    if (verify && receipts!=3) return 4;
    if (trace) printf("[syllable-label] decoration-close=%d detached=1 joined=1 PASS\n",clicks);
    return 0;
}
}
int main(int argc,char **argv) try {
    verify=argc==2 && !strcmp(argv[1],"--verify");
    trace=verify || (argc==2 && !strcmp(argv[1],"--session"));
    return run();
} catch (const std::exception &e) { fprintf(stderr,"syllable-about: %s\n",e.what()); return 5; }
