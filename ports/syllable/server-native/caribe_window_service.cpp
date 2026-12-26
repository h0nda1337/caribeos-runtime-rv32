// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <appserver/protocol.h>
#include <gui/window.h>
#include <util/messenger.h>
#include "sapplication.h"
#include "swindow.h"
#include "sfont.h"
#ifdef CARIBE_SYLLABLE_PNG
#include "bitmap.h"
#endif
#include "caribe_font_wire.h"
#ifdef CARIBE_SYLLABLE_LABEL
#include "caribe_label_wire.h"
#endif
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
#ifdef CARIBE_SYLLABLE_WIDGET
Layer *owned_view(Layer *root, uint32 handle) {
    if (uint32(root->GetHandle()) == handle) return root;
    for (Layer *c=root->GetBottomChild(); c; c=c->GetHigherSibling())
        if (uint32(c->GetHandle()) == handle) return c;
    return nullptr;
}
bool view_request(SrvWindow &win, uint32 code, const void *wire, size_t size, const CaribePeer &peer) {
    if (code == WR_CREATE_VIEW ? !caribe_peer_reply_matches(wire,size,peer) : peer.reply != 0) return false;
    Message req;
    if (req.Unflatten(static_cast<const uint8*>(wire),size) || req.GetCode()!=code) return false;
    Layer *root=win.GetClientView();
    int32 top=-1, handle=-1;
    bool own=!req.FindInt32("top_view",&top) && top==root->GetHandle();
    if (code == WR_DELETE_VIEW) {
        if (!own || req.FindInt32("handle",&handle) || handle==top || !owned_view(root,handle)) return false;
    } else {
        Rect frame, bounds=root->GetBounds(); Point scroll; Color32_s color;
        const char *name=nullptr; void *cookie=nullptr;
        int32 flags, hidden; unsigned children=0;
        for (Layer *c=root->GetBottomChild(); c; c=c->GetHigherSibling()) ++children;
        int allowed_flags = WID_WILL_DRAW|WID_CLEAR_BACKGROUND;
#ifdef CARIBE_SYLLABLE_LABEL
        allowed_flags |= WID_FULL_UPDATE_ON_RESIZE;
#endif
        if (!own || children>=16 || req.FindInt32("parent_view",&handle) || handle!=top ||
            req.FindInt32("flags",&flags) || (flags & ~allowed_flags) ||
            req.FindRect("frame",&frame) || !bounded(frame,0,0,bounds.right,bounds.bottom) ||
            req.FindString("name",&name) || !*name || strlen(name)>63 ||
            !caribe_width::utf8(reinterpret_cast<const uint8_t*>(name),strlen(name)) ||
            req.FindPointer("user_object",&cookie) || !cookie ||
            req.FindInt32("hide_count",&hidden) || hidden<0 || hidden>1 ||
            req.FindPoint("scroll_offset",&scroll) || scroll.x!=0 || scroll.y!=0 ||
            req.FindColor32("fg_color",&color) || req.FindColor32("bg_color",&color) ||
            req.FindColor32("er_color",&color)) {
            Message denied; denied.AddInt32("error",-EINVAL);
            req.SendReply(&denied,(Handler*)nullptr,200000);
            return false;
        }
    }
    win.DispatchMessage(&req);
    return true;
}
#endif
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
#ifdef CARIBE_SYLLABLE_WIDGET
    Layer *root=view, *update_target=nullptr;
#endif
    for (int i=0; i<packet.nCount; ++i) {
        GRndHeader_s cmd;
        if (size-used < sizeof(cmd)) return false;
        const uint8 *p = packet.aBuffer+used;
        memcpy(&cmd,p,sizeof(cmd));
#ifdef CARIBE_SYLLABLE_WIDGET
        view=owned_view(root,cmd.hViewToken);
        if (!view || (updating && view!=update_target)) return false;
        visible=view->IsVisible();
#endif
        if (cmd.hViewToken != uint32(view->GetHandle()) || cmd.nSize > size-used) return false;
        switch (cmd.nCmd) {
        case DRC_SHOW_VIEW: {
#ifdef CARIBE_SYLLABLE_WIDGET
            // Visibility changes the entire subtree. Later commands need a new batch.
            if (i+1 != packet.nCount) return false;
#endif
            if (cmd.nSize != sizeof(GRndShowView_s) || updating || p[sizeof(cmd)] > 1 ||
                bool(p[sizeof(cmd)]) == visible) return false;
            visible = !visible;
            break;
        }
        case DRC_BEGIN_UPDATE:
            if (cmd.nSize != sizeof(cmd) || updating || !win.GetPaintCounter()) return false;
#ifdef CARIBE_SYLLABLE_WIDGET
            update_target=view;
#endif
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
#ifdef CARIBE_SYLLABLE_PNG
        case DRC_SET_DRAWING_MODE: {
            if(cmd.nSize!=sizeof(GRndSetDrawingMode_s)) return false;
            int mode; memcpy(&mode,p+sizeof(cmd),sizeof(mode));
            if(mode!=DM_COPY && mode!=DM_BLEND) return false;
            break;
        }
        case DRC_DRAW_BITMAP: {
            if(cmd.nSize!=sizeof(GRndDrawBitmap_s) || !visible) return false;
            GRndDrawBitmap_s draw; memcpy(&draw,p,sizeof(draw));
            auto *bitmap=win.GetApp()->OwnedBitmap(draw.hBitmapToken);
            Rect s=draw.cSrcRect,d=draw.cDstRect;
            if(!bitmap || !bounded(s,0,0,bitmap->m_nWidth-1,bitmap->m_nHeight-1) ||
               !bounded(d,0,0,view->GetBounds().right,view->GetBounds().bottom) ||
               s.Size()!=d.Size()) return false;
            for(float v:{s.left,s.top,s.right,s.bottom,d.left,d.top,d.right,d.bottom})
                if(v!=static_cast<int>(v)) return false;
            break;
        }
#endif
        case DRC_SET_FONT: {
            int font;
            if (cmd.nSize != sizeof(GRndSetFont_s)) return false;
            memcpy(&font,p+offsetof(GRndSetFont_s,hFontID),sizeof(font));
            if (font <= 0 || !win.GetApp()->GetFont(font)) return false;
            break;
        }
#ifdef CARIBE_SYLLABLE_LABEL
        case DRC_DRAW_TEXT: {
            static_assert(offsetof(GRndDrawText_s,cPos)==12 && offsetof(GRndDrawText_s,nFlags)==28 &&
                          offsetof(GRndDrawText_s,nLength)==32 && offsetof(GRndDrawText_s,zString)==caribe_label::payload &&
                          sizeof(GRndDrawText_s)==40);
            if (!visible || !caribe_label::text(p,cmd.nSize)) return false;
            float r[4]; memcpy(r,p+offsetof(GRndDrawText_s,cPos),sizeof(r));
            if (!bounded(Rect(r[0],r[1],r[2],r[3]),0,0,view->GetBounds().right,view->GetBounds().bottom)) return false;
            break;
        }
        case DRC_INVALIDATE_VIEW:
            if (cmd.nSize!=sizeof(GRndInvalidateView_s) || p[sizeof(cmd)]!=0 || updating || view==root) return false;
            break;
#endif
#ifdef CARIBE_SYLLABLE_WIDGET
        case DRC_SET_COLOR32: {
            int pen;
            if (cmd.nSize != sizeof(GRndSetColor32_s)) return false;
            memcpy(&pen,p+offsetof(GRndSetColor32_s,nWhichPen),sizeof(pen));
            if (pen!=PEN_HIGH && pen!=PEN_LOW && pen!=PEN_ERASE) return false;
            break;
        }
#endif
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
#ifdef CARIBE_SYLLABLE_WIDGET
            else if (code==WR_CREATE_VIEW || code==WR_DELETE_VIEW) {
                view_request(*win,code,&packet,len,peer);
            }
#endif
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
