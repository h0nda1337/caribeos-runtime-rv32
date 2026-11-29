// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/msgport.h>
#include <atheos/threads.h>
#include <atheos/time.h>
#include <gui/view.h>
#include <gui/window.h>
#include <gui/exceptions.h>
#include <util/application.h>
#include "thread_runtime.h"
#include <atomic>
#include <cstdio>
#include <stdexcept>
#include <unistd.h>

using namespace os;
namespace {
std::atomic<int> paint_tid{0}, click_tid{0}, detached{0};
class Canvas final : public View {
public:
    Canvas() : View(Rect(0,0,239,127),"canvas",CF_FOLLOW_NONE,WID_WILL_DRAW) {}
    void Paint(const Rect &) override {
        FillRect(GetBounds(),Color32_s(30,125,144));
        FillRect(Rect(24,28,93,67),clicked ? Color32_s(92,219,161) : Color32_s(235,190,72));
        paint_tid.store(get_thread_id(nullptr));
    }
    void MouseDown(const Point &p, uint32 button) override {
        if (button!=1 || p.x<24 || p.x>93 || p.y<28 || p.y>67) return;
        clicked=true;
        FillRect(Rect(24,28,93,67),Color32_s(92,219,161));
        Sync();
        click_tid.store(get_thread_id(nullptr));
    }
    void DetachedFromWindow() override { ++detached; }
private:
    bool clicked=false;
};
bool await_worker(const std::atomic<int> &value, int expected) {
    auto deadline=get_system_time()+15000000;
    while (expected>0 && !value.load() && get_system_time()<deadline) snooze(10000);
    return expected>0 && value.load()==expected;
}
int run() {
    Application app("application/caribe-widget");
    app.Unlock(); // The window worker also needs the application list lock on close.
    port_info server{};
    if (get_port_info(app.GetServerPort(),&server)) return 1;
    try {
        Window invalid(Rect(1,1,2,2),"invalid","invalid",WND_SINGLEBUFFER);
        return 2;
    } catch (const GeneralFailure &e) { if (e.code()!=EINVAL) return 2; }
    Window *window=new Window(Rect(144,128,383,255),"widget","CaribeOS",WND_SINGLEBUFFER);
    port_id events=window->GetMsgPort();
    View outside(Rect(0,0,400,300),"outside");
    try { window->AddChild(&outside); return 2; }
    catch (const std::runtime_error &) {
        if (outside.GetWindow() || outside.GetParent()) return 2;
    }
    window->AddChild(new Canvas);
    window->Show();
    int tid=window->GetThread();
    if (tid==get_thread_id(nullptr) || !await_worker(paint_tid,tid)) {
        fprintf(stderr,"[syllable-widget] expected worker=%d observed paint=%d\n",tid,paint_tid.load());
        return 3;
    }
    window->Lock(); window->Sync(); window->Unlock();
    printf("[syllable-widget] client=%d server=%d worker=%d paint=%d rollback=1 ready\n",
           int(getpid()),int(server.pi_owner),tid,paint_tid.load()); fflush(stdout);
    if (!await_worker(click_tid,tid)) return 4;
    printf("[syllable-widget] click=%d\n",click_tid.load()); fflush(stdout);
    char line[16];
    if (!fgets(line,sizeof(line),stdin) || strcmp(line,"close\n")) return 5;
    window->Close();
    port_info dead{};
    if (detached!=1 || get_port_info(events,&dead)!=-1 || errno!=ENOENT ||
        caribe_syllable_threads_shutdown()) return 6;
    puts("[syllable-widget] detached=1 joined=1 events=revoked PASS");
    return 0;
}
}
int main() try {
    int rc=run();
    if (rc) fprintf(stderr,"[syllable-widget] failed step=%d errno=%d\n",rc,errno);
    return rc;
} catch (const std::exception &e) { fprintf(stderr,"[syllable-widget] %s\n",e.what()); return 7; }
