// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_tasks.h"
#include "caribe_session.h"
#include "caribe_preferences.h"
#include "config.h"
#include <appserver/protocol.h>
#include <gui/window.h>
#include <util/messenger.h>
#include "sapplication.h"
#include "swindow.h"
#include "layer.h"
#include <cstdio>
#include <cstring>

namespace caribe_tasks {
namespace {
// Window creation, removal and event delivery are serialized by AppServer.
// A tombstone outlives its window only until the delete event is enqueued.
struct Task {
    SrvWindow *window=nullptr;
    port_id target=0;
    bool published=false,visible=false,minimized=false;
    char title[256]{};
};
Task tasks[8];
proc_id owner=0,supervisor=0;
proc_id browser=0,editor=0;
SrvWindow *dock=nullptr;

bool publish(Task &item) {
    auto *w=item.window;
    if(!w && !item.published) return true;
    bool visible=w && w->GetClientView()->IsVisible();
    bool minimized=w && w->IsMinimized();
    if(w && !item.published && !visible && !minimized) return true;
    if(w && item.published && visible==item.visible && minimized==item.minimized &&
       !strcmp(w->GetTitle(),item.title)) return true;

    char id[32];
    snprintf(id,sizeof(id),"os/Window/%d",item.target);
    os::Message msg(WindowEvent);
    if(msg.AddString("id",id) || msg.AddInt64("target",item.target)) return false;
    if(w) {
        if((!item.published && msg.AddBool("event_registered",true)) ||
           msg.AddString("title",w->GetTitle()) ||
           msg.AddString("application",w->GetApp()->GetName().c_str()) ||
           msg.AddInt64("desktop_mask",w->GetDesktopMask()) ||
           msg.AddBool("visible",visible) || msg.AddBool("minimized",minimized)) return false;
    } else if(msg.AddBool("event_unregistered",true)) return false;

    // Never wait on a window worker that can itself be waiting for AppServer.
    if(dock->GetAppTarget()->SendMessage(&msg,static_cast<os::Handler *>(nullptr),0)) return false;
    printf("[tasks] %s target=%d visible=%d minimized=%d\n",
           !w?"remove":item.published?"update":"add",item.target,visible,minimized);
    fflush(stdout);
    if(w) {
        item.visible=visible;
        item.minimized=minimized;
        item.published=true;
        snprintf(item.title,sizeof(item.title),"%s",w->GetTitle());
    } else item=Task{};
    return true;
}
}

SrvWindow *attached_dock() { return dock; }

bool drag_source(SrvWindow &w) {
    return browser && w.GetApp()->GetOwner()==browser && w.GetFlags()==os::WND_SINGLEBUFFER;
}

bool drop_target(SrvWindow &w) {
    return editor && w.GetApp()->GetOwner()==editor && w.GetFlags()==os::WND_SINGLEBUFFER;
}

SrvWindow *resolve_reveal(const CaribePeer &peer,const void *data,size_t bytes) {
    // The session can name one of its live application PIDs. It cannot
    // provide a server address, choose a desktop or move arbitrary layers.
    int32 pid=0;
    if(!dock || !supervisor || peer.pid!=supervisor || peer.reply || peer.events<=0 ||
       peer.events!=caribe_session::listener() || bytes!=sizeof(pid)) return nullptr;
    memcpy(&pid,data,sizeof(pid));
    if(pid<=0) return nullptr;
    for(const auto &item:tasks) {
        auto *w=item.window;
        if(w && item.published && w->GetApp()->GetOwner()==pid && w->GetMsgPort()==item.target &&
           (w->IsMinimized() || w->GetClientView()->IsVisible())) return w;
    }
    return nullptr;
}

void observe(SrvWindow &window,bool closing) {
    if(!owner) return;
    if(window.GetApp()->GetOwner()==owner) {
        if(closing && dock==&window) {
            dock=nullptr;
            owner=supervisor=browser=editor=0;
            for(auto &item:tasks) item=Task{};
        } else if(!closing && window.GetFlags()==(os::WND_NO_BORDER|os::WND_SINGLEBUFFER)) {
            dock=&window;
        }
        return;
    }
    // No Desktop background, system popup, tool or other undecorated window.
    if(window.GetFlags()!=os::WND_SINGLEBUFFER) return;
    if(closing && drag_source(window)) browser=0;
    if(closing && drop_target(window)) editor=0;
    Task *slot=nullptr;
    for(auto &item:tasks) {
        if(item.window==&window) {
            if(closing) {
                if(item.published) item.window=nullptr;
                else item=Task{};
            }
            return;
        }
        if(!slot && !item.target) slot=&item;
    }
    if(!closing && slot) {
        slot->window=&window;
        slot->target=window.GetMsgPort();
    }
}

void drain() {
    if(!dock || !dock->GetAppTarget()) return;
    for(auto &item:tasks) if(item.target && !publish(item)) break;
}

bool dispatch(uint32 code,const void *data,size_t bytes,const CaribePeer &peer) {
    if(code!=Attach && code!=os::WR_ACTIVATE && code!=caribe_preferences::Raise &&
       code!=BindBrowser && code!=BindEditor) return false;
    int32 token=0;
    if(bytes!=sizeof(token) || peer.reply) return true;
    memcpy(&token,data,sizeof(token));
    if(token<=0) return true;
    if(code==BindBrowser || code==BindEditor) {
        if(!supervisor || peer.pid!=supervisor || peer.events<=0 ||
           peer.events!=caribe_session::listener()) return true;
        auto *app=SrvApplication::FindApp(token);
        const bool source=code==BindBrowser;
        if(!app || app->GetName()!=(source ? "application/x-vnd.syllable-FileBrowser" :
                                             "application/x-vnd.syllable-AEdit")) return true;
        (source ? browser : editor)=token;
        caribe_session::record("[drop] bind session=%d %s=%d\n",int(peer.pid),source?"browser":"editor",token);
        return true;
    }
    if(code==caribe_preferences::Raise) {
        if(peer.pid!=supervisor || peer.events<=0 || peer.events!=caribe_session::listener() ||
           token>caribe_preferences::ReadRaise)
            return true;
        auto *config=AppserverConfig::GetInstance();
        if(token!=caribe_preferences::ReadRaise) config->SetPopoupSelectedWindows(token==2);
        const int32 result=config->GetPopoupSelectedWindows();
        caribe_session::record("[prefs] AppServer raise=%d supervisor=%d\n",int(result),int(peer.pid));
        if(caribe_peer_send(peer.events,caribe_preferences::Report,&result,sizeof(result),200000,0,0))
            caribe_session::record("[prefs] report failed\n");
        return true;
    }
    if(code==Attach) {
        // XNU attests the sender's ownership of the inherited session listener.
        if(owner || peer.events<=0 || peer.events!=caribe_session::listener()) return true;
        auto *app=SrvApplication::FindApp(token);
        if(!app || app->GetName()!="application/syllable-Dock") return true;
        owner=token;
        supervisor=peer.pid;
        printf("[tasks] registered Dock pid=%d supervisor=%d\n",owner,peer.pid);
        fflush(stdout);
        return true;
    }
    if(!dock || peer.pid!=owner || peer.events) return true;
    for(auto &item:tasks) {
        if(!item.window || !item.published || item.target!=token) continue;
        auto *w=item.window;
        if(w->GetMsgPort()!=token || (!w->IsMinimized() && !w->GetClientView()->IsVisible())) break;
        const bool restore=w->IsMinimized();
        os::Message activate(os::WR_ACTIVATE);
        w->DispatchMessage(&activate);
        printf("[tasks] activate target=%d owner=%d restore=%d visible=%d\n",
               token,w->GetApp()->GetOwner(),restore,w->GetClientView()->IsVisible());
        fflush(stdout);
        break;
    }
    return true;
}
}
