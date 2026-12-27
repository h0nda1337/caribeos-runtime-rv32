// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <atheos/threads.h>
#include <gui/menu.h>
#include <util/application.h>
#include "thread_runtime.h"
#include <atomic>
#include <cstdio>
#include <stdexcept>

// In this profile a window owns a persistent, single-level popup. Only the
// application controller can create/join its native worker. The message is
// a doorbell: never deserialize a Menu pointer or a thread ID from IPC.
namespace caribe_menu {
enum : uint32 { Open=0x434d4f50, Reap=0x434d5250, CloseBar=0x434d4342 };
enum State : unsigned { Idle, Filling, Queued, Showing, Finished, Joining };
inline std::atomic<unsigned> state{Idle};
inline os::Menu *menu;
inline os::Point origin;
inline thread_id worker;
inline bool defer(os::Menu *value,const os::Point &point) {
    if(get_thread_id(nullptr)==get_process_id(nullptr)) return false;
    unsigned idle=Idle;
    if(!state.compare_exchange_strong(idle,Filling)) return true;
    menu=value;
    origin=point;
    state.store(Queued,std::memory_order_release);
    if(os::Application::GetInstance()->PostMessage(Open)<0) state.store(Idle);
    return true;
}
inline void finished(thread_id id) {
    worker=id;
    unsigned showing=Showing;
    if(state.compare_exchange_strong(showing,Finished))
        os::Application::GetInstance()->PostMessage(Reap);
}
inline void reap(os::Application *app) {
    unsigned finished=Finished;
    if(!state.compare_exchange_strong(finished,Joining)) return;
    int status=-1;
    // Window::~Window re-enters the application lock to remove its entry.
    if(app) app->Unlock();
    int rc=caribe_syllable_thread_join(worker,&status);
    if(app) app->Lock();
    if(rc || status) throw std::runtime_error("MenuWindow join failed");
    state.store(Idle,std::memory_order_release);
    puts("[menu] window worker joined PASS");
    fflush(stdout);
}
inline bool dispatch(os::Application *app,os::Message *message) {
    if(message->GetCode()==Open) {
        unsigned queued=Queued;
        if(state.compare_exchange_strong(queued,Showing)) {
            menu->Open(origin);
            puts("[menu] opened by application controller");
            fflush(stdout);
        }
    } else if(message->GetCode()==Reap) {
        reap(app);
    } else return false;
    return true;
}
}
