// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <appserver/protocol.h>
#include <gui/window.h>
#include <util/messenger.h>
#include "sapplication.h"
#include "swindow.h"
#include "sfont.h"
#include "caribe_font_wire.h"
#include <cerrno>
#include <cstddef>
#include <memory>

using namespace os;
namespace {
struct Layers {
    Layers() { if (g_cLayerGate.Close() != 0) abort(); }
    ~Layers() { if (g_cLayerGate.Open() != 0) abort(); }
};
struct Port {
    port_id id;
    ~Port() { if (id > 0) delete_port(id); }
};
bool bounded(Rect r, float left, float top, float right, float bottom) {
    return r.left >= left && r.top >= top && r.right <= right && r.bottom <= bottom &&
           r.left <= r.right && r.top <= r.bottom;
}
bool render_ok(SrvWindow &win, WR_Render_s &packet, size_t size, const CaribePeer &peer) {
    constexpr size_t header = sizeof(WR_Render_s)-RENDER_BUFFER_SIZE;
    static_assert(header == 12);
    Layer *view = win.GetClientView();
    if (size < header || packet.m_hTopView != view->GetHandle() ||
        (peer.reply ? packet.hReply != peer.reply : packet.hReply != -1) ||
        packet.nCount < 0 || packet.nCount > 128) return false;
    size -= header;
    size_t used = 0;
    bool visible = view->IsVisible(), updating = false;
    for (int i=0; i<packet.nCount; ++i) {
        GRndHeader_s cmd;
        if (size-used < sizeof(cmd)) return false;
        const uint8 *p = packet.aBuffer+used;
        memcpy(&cmd,p,sizeof(cmd));
        if (cmd.hViewToken != uint32(view->GetHandle()) || cmd.nSize > size-used) return false;
        switch (cmd.nCmd) {
        case DRC_SHOW_VIEW: {
            if (cmd.nSize != sizeof(GRndShowView_s) || updating || p[sizeof(cmd)] > 1 ||
                bool(p[sizeof(cmd)]) == visible) return false;
            visible = !visible;
            break;
        }
        case DRC_BEGIN_UPDATE:
            if (cmd.nSize != sizeof(cmd) || updating || !win.GetPaintCounter()) return false;
            updating = true; break;
        case DRC_END_UPDATE:
            if (cmd.nSize != sizeof(cmd) || !updating) return false;
            updating = false; break;
        case DRC_FILL_RECT32: {
            if (cmd.nSize != sizeof(GRndFillRect32_s) || !visible) return false;
            float r[4];
            memcpy(r,p+offsetof(GRndFillRect32_s,sRect),sizeof(r));
            if (!bounded(Rect(r[0],r[1],r[2],r[3]),0,0,view->GetBounds().right,view->GetBounds().bottom)) return false;
            break;
        }
        case DRC_SET_FONT: {
            int font;
            if (cmd.nSize != sizeof(GRndSetFont_s)) return false;
            memcpy(&font,p+offsetof(GRndSetFont_s,hFontID),sizeof(font));
            if (font <= 0 || !win.GetApp()->GetFont(font)) return false;
            break;
        }
        default: return false;
        }
        used += cmd.nSize;
    }
    return used == size && !updating;
}
}

void SrvApplication::OpenNativeWindow(Message &req, const CaribePeer &peer) {
    Message reply;
    auto app = FindApp(peer.pid);
    Rect frame;
    const char *title = nullptr;
    void *cookie = nullptr;
    int32 events, flags, desktops;
    int err = EINVAL;
    if (!app || peer.events <= 0 || peer.events == peer.reply ||
        req.FindInt32("event_port",&events) || events != peer.events) err = EPERM;
    else if (app->m_cWindows.size() >= 4) err = ENOSPC;
    else if (!req.FindString("title",&title) && *title && strlen(title) <= 63 &&
             caribe_width::utf8(reinterpret_cast<const uint8_t*>(title),strlen(title)) &&
             !req.FindPointer("user_obj",&cookie) && cookie &&
             !req.FindInt32("flags",&flags) && flags == WND_SINGLEBUFFER &&
             !req.FindInt32("desktop_mask",&desktops) && desktops == CURRENT_DESKTOP &&
             !req.FindRect("frame",&frame) && bounded(frame,8,32,791,591) &&
             frame.Width() >= 96 && frame.Width() <= 512 && frame.Height() >= 48 && frame.Height() <= 384) {
        Port cmd{caribe_peer_channel(get_app_server_port(),peer.pid,events)};
        if (cmd.id <= 0) err = errno;
        else {
            Layers lock;
            try {
                std::unique_ptr<SrvWindow> window(new SrvWindow(title,cookie,flags,desktops,frame,app,events,cmd.id));
                cmd.id = -1;
                window->Show(false);
                auto inserted = app->m_cWindows.insert(window.get());
                try {
                    if (!reply.AddInt32("error",0) && !reply.AddInt32("cmd_port",window->GetMsgPort()) &&
                        !reply.AddInt32("top_view",window->GetClientView()->GetHandle()) &&
                        !req.SendReply(&reply,(Handler*)nullptr,200000)) { window.release(); return; }
                } catch (...) { app->m_cWindows.erase(inserted.first); throw; }
                app->m_cWindows.erase(inserted.first);
                return;
            } catch (...) { err = ENOMEM; }
        }
    }
    Message failure;
    failure.AddInt32("error",-err);
    req.SendReply(&failure,(Handler*)nullptr,200000);
}

void SrvApplication::PollNativeWindows(bool shutdown) {
    // One controller, one packet per window per pass: keep input and other apps live.
    static WR_Render_s packet;
    for (auto it=m_cWindows.begin(); it!=m_cWindows.end();) {
        auto current = it++;
        SrvWindow *win = *current;
        bool close = shutdown;
        Message close_req;
        bool ack_close = false;
        if (!close) {
            CaribePeer peer; uint32 code; size_t len;
            if (caribe_peer_receive(win->GetMsgPort(),&code,&packet,sizeof(packet),0,&len,&peer)) {
                if (errno != ENOENT) continue;
                close = true; // XNU revoked the peer event anchor.
            } else if (peer.pid != m_hOwner) continue;
            else if (code == WR_RENDER) {
                if (render_ok(*win,packet,len,peer)) win->DispatchMessage(&packet,code);
                else if (peer.reply > 0) {
                    int32 error = -EINVAL;
                    send_msg_x(peer.reply,0,&error,sizeof(error),200000);
                }
            } else if (code == WR_PAINT_FINISHED && !len && win->GetPaintCounter() > 0) {
                win->DispatchMessage(&packet,code);
            } else if (code == AR_CLOSE_WINDOW && caribe_peer_reply_matches(&packet,len,peer) &&
                       !close_req.Unflatten(reinterpret_cast<const uint8*>(&packet),len) && close_req.GetCode()==AR_CLOSE_WINDOW) {
                int32 top;
                if (!close_req.FindInt32("top_view",&top) && top == win->GetClientView()->GetHandle()) close = ack_close = true;
            }
        }
        if (close) {
            { Layers lock; m_cWindows.erase(current); delete win; }
            if (ack_close) {
                Message reply; reply.AddInt32("error",0); close_req.SendReply(&reply,(Handler*)nullptr,200000);
            }
        }
    }
}
