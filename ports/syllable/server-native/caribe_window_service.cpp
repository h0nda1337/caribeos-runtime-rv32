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
#ifdef CARIBE_SYLLABLE_DESKTOP
#include "caribe_display.h"
#include "caribe_tasks.h"
#endif
#ifdef CARIBE_SYLLABLE_LABEL
#include "caribe_label_wire.h"
#endif
#include <cerrno>
#include <cstddef>
#include <memory>
#ifdef CARIBE_SYLLABLE_APPS
#include <cstdio>
#include "wndborder.h"
#endif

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
#ifdef CARIBE_SYLLABLE_APPS
bool point_in_range(const uint8 *bytes, float maximum=2048) {
    float p[2];
    memcpy(p,bytes,sizeof(p));
    return p[0]>=-2048 && p[0]<=maximum && p[1]>=-2048 && p[1]<=maximum;
}
Rect wire_rect(const uint8 *bytes) {
    float r[4];
    memcpy(r,bytes,sizeof(r));
    return Rect(r[0],r[1],r[2],r[3]);
}
unsigned count_views(Layer *root) {
    unsigned count=1;
    for(Layer *c=root->GetBottomChild(); c; c=c->GetHigherSibling()) count+=count_views(c);
    return count;
}
constexpr unsigned max_views=48;
// The server applies WR_RENDER only after validating every command. Project
// earlier resizes in this packet, never changes in later packets or peers.
struct FrameProjection {
    struct Size { Layer *view; float right,bottom; } sizes[max_views];
    unsigned used=0;
    Rect bounds(Layer *view) const {
        for(unsigned i=0;i<used;++i)
            if(sizes[i].view==view) return Rect(0,0,sizes[i].right,sizes[i].bottom);
        return view->GetBounds();
    }
    bool resize(Layer *view,Rect frame) {
        const Rect limit=bounds(view->GetParent());
        if(!bounded(frame,0,0,limit.right,limit.bottom)) return false;
        unsigned i=0;
        while(i<used && sizes[i].view!=view) ++i;
        if(i==max_views) return false;
        sizes[i]={view,frame.Width(),frame.Height()};
        if(i==used) ++used;
        return true;
    }
};
bool accepts_child(Layer *root, Layer *parent) {
    if(!parent || count_views(root)>=max_views) return false;
    for(int depth=0;parent && depth<6;depth++,parent=parent->GetParent())
        if(parent==root) return true;
    return false;
}
#endif
Layer *owned_view(Layer *root, uint32 handle) {
    if (uint32(root->GetHandle()) == handle) return root;
    for (Layer *c=root->GetBottomChild(); c; c=c->GetHigherSibling()) {
#ifdef CARIBE_SYLLABLE_APPS
        if(Layer *found=owned_view(c,handle)) return found;
#else
        if (uint32(c->GetHandle()) == handle) return c;
#endif
    }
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
        int32 flags=0, hidden=0;
        int allowed_flags = WID_WILL_DRAW|WID_CLEAR_BACKGROUND;
#ifdef CARIBE_SYLLABLE_LABEL
        allowed_flags |= WID_FULL_UPDATE_ON_RESIZE;
#endif
        Layer *parent=!req.FindInt32("parent_view",&handle) ? owned_view(root,handle) : nullptr;
#ifdef CARIBE_SYLLABLE_APPS
        bool allowed=accepts_child(root,parent);
        if(parent) bounds=parent->GetBounds();
        allowed_flags|=WID_TRANSPARENT;
#else
        unsigned children=0;
        for(Layer *c=root->GetBottomChild(); c; c=c->GetHigherSibling()) ++children;
        bool allowed=children<16 && parent==root;
#endif
        if (!own || !allowed ||
            req.FindInt32("flags",&flags) || (flags & ~allowed_flags) ||
            req.FindRect("frame",&frame) || !bounded(frame,0,0,bounds.right,bounds.bottom) ||
            req.FindString("name",&name) || !name || strlen(name)>63 ||
#ifndef CARIBE_SYLLABLE_APPS
            !*name ||
#endif
            !caribe_width::utf8(reinterpret_cast<const uint8_t*>(name),strlen(name)) ||
            req.FindPointer("user_object",&cookie) || !cookie ||
            req.FindInt32("hide_count",&hidden) || hidden<0 || hidden>1 ||
            req.FindPoint("scroll_offset",&scroll) || scroll.x!=0 || scroll.y!=0 ||
            req.FindColor32("fg_color",&color) || req.FindColor32("bg_color",&color) ||
            req.FindColor32("er_color",&color)) {
#ifdef CARIBE_SYLLABLE_APPS
            fprintf(stderr,"[AppServer] rejected view parent=%d flags=%x frame=%g,%g,%g,%g hidden=%d\n",
                    handle,flags,frame.left,frame.top,frame.right,frame.bottom,hidden);
#endif
            Message denied; denied.AddInt32("error",-EINVAL);
            req.SendReply(&denied,(Handler*)nullptr,200000);
            return false;
        }
    }
    win.DispatchMessage(&req);
    return true;
}
#endif
#ifdef CARIBE_SYLLABLE_APPS
#ifdef CARIBE_SYLLABLE_DESKTOP
bool icon_request(SrvWindow &win,const void *wire,size_t size,const CaribePeer &peer) {
    if(peer.events || !caribe_peer_reply_matches(wire,size,peer)) return false;
    Message req;
    if(req.Unflatten(static_cast<const uint8*>(wire),size) || req.GetCode()!=WR_SET_ICON ||
       !req.IsSourceWaiting()) return false;
    int32 handle=-1;
    auto *icon=!req.FindInt32("handle",&handle) ? win.GetApp()->OwnedBitmap(handle) : nullptr;
    if(win.GetFlags()!=WND_SINGLEBUFFER || !icon || !icon->m_bCaribeSurface ||
       icon->m_nWidth<1 || icon->m_nWidth>64 || icon->m_nHeight<1 || icon->m_nHeight>64) {
        Message denied;
        denied.AddInt32("error",-EINVAL);
        req.SendReply(&denied,static_cast<Handler*>(nullptr),200000);
        return false;
    }
    win.DispatchMessage(&req);
    if(win.GetIcon()!=icon) return false;
    printf("[AppServer] window icon pid=%d size=%dx%d\n",peer.pid,icon->m_nWidth,icon->m_nHeight);
    fflush(stdout);
    return true;
}
#endif

bool window_request(SrvWindow &win,uint32 code,const void *wire,size_t size,const CaribePeer &peer) {
    Message req;
    if(peer.reply || req.Unflatten(static_cast<const uint8*>(wire),size) || req.GetCode()!=code) return false;
    if(code==WR_SET_TITLE) {
        const char *title=nullptr;
        if(req.FindString("title",&title) || !title || !*title || strlen(title)>255 ||
           !caribe_width::utf8(reinterpret_cast<const uint8_t*>(title),strlen(title))) return false;
#ifdef CARIBE_SYLLABLE_DESKTOP
    } else if(code==WR_SET_SIZE_LIMITS) {
        Point lo,hi;
        if(peer.events || win.GetFlags()!=WND_SINGLEBUFFER || !win.GetWndBorder() ||
           req.FindPoint("min_size",&lo) || req.FindPoint("max_size",&hi)) return false;
        const Rect frame=win.GetClientView()->GetBounds();
        auto axis=[](float low,float size,float high,float floor) {
            return low>=floor && low<=size && size<=high && high<=4096 &&
                   low==int(low) && high==int(high);
        };
        if(!axis(lo.x,frame.Width(),hi.x,160) || !axis(lo.y,frame.Height(),hi.y,80)) return false;
        // A single RV32 scanout backs all desktops. Keep the backing view bounded.
        if(hi.x>800) hi.x=800;
        if(hi.y>600) hi.y=600;
        win.GetWndBorder()->SetSizeLimits(lo,hi);
        printf("[AppServer] size limits pid=%d min=%dx%d max=%dx%d\n",
               peer.pid,int(lo.x),int(lo.y),int(hi.x),int(hi.y));
        fflush(stdout);
        return true;
#endif
    } else if(code==WR_MAKE_FOCUS) {
        bool focus=false;
        if(req.FindBool("focus",&focus) || !win.GetClientView()->IsVisible()) return false;
    } else return false;
    win.DispatchMessage(&req);
    return true;
}
struct RenderTrace {
    int owner,port,expected,top,reply,claimed,count;
    size_t bytes;
    uint32 index=0,code=0,token=0,size=0;
    bool accepted=false;
    ~RenderTrace() {
        if(!accepted) fprintf(stderr,"[AppServer] rejected render i=%u cmd=%u layer=%u size=%u "
                             "owner=%d port=%d root=%d/%d reply=%d/%d count=%d bytes=%zu\n",
                             index,code,token,size,owner,port,top,expected,claimed,reply,count,bytes);
    }
};
#endif
bool render_ok(SrvWindow &win, WR_Render_s &packet, size_t size, const CaribePeer &peer) {
    constexpr size_t header = sizeof(WR_Render_s)-RENDER_BUFFER_SIZE;
    static_assert(header == 12);
    Layer *view = win.GetClientView();
#ifdef CARIBE_SYLLABLE_APPS
    RenderTrace trace{peer.pid,win.GetMsgPort(),int(view->GetHandle()),size>=header?int(packet.m_hTopView):-1,
                      peer.reply,size>=header?int(packet.hReply):-1,size>=header?int(packet.nCount):-1,size};
    Layer *scrolled=nullptr;
    Point projected(0,0);
    FrameProjection frames;
    constexpr float scroll_limit=262144; // 4096 tab stops, up to 64 pixels each.
    const bool editor=win.GetApp()->GetName()=="application/x-vnd.syllable-AEdit";
    const bool browser=win.GetApp()->GetName()=="application/x-vnd.syllable-FileBrowser";
#endif
    auto boundsOf=[&](Layer *target) {
#ifdef CARIBE_SYLLABLE_APPS
        return frames.bounds(target);
#else
        return target->GetBounds();
#endif
    };
    if (size < header || packet.m_hTopView != view->GetHandle() ||
        (peer.reply ? packet.hReply != peer.reply : packet.hReply != -1) ||
        packet.nCount < 0 || uint32(packet.nCount) > RENDER_BUFFER_SIZE/sizeof(GRndHeader_s)) return false;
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
#ifdef CARIBE_SYLLABLE_APPS
        trace.index=i; trace.code=cmd.nCmd; trace.token=cmd.hViewToken; trace.size=cmd.nSize;
#endif
#ifdef CARIBE_SYLLABLE_WIDGET
        view=owned_view(root,cmd.hViewToken);
        if (!view || (updating && view!=update_target)) return false;
        visible=view->IsVisible();
#endif
#ifdef CARIBE_SYLLABLE_APPS
        auto *parent=view->GetParent();
        const bool field=(editor || browser) && view!=root && parent && !view->GetBottomChild() &&
                         !strcmp(view->GetName(),"edit_box");
        const bool filename=field && !strcmp(parent->GetName(),"work_name") && parent->GetParent() &&
                            !strcmp(parent->GetParent()->GetName(),editor ? "work_save" : "work_entry") &&
                            parent->GetParent()->GetParent()==root;
        const bool text=field && (filename || (editor && !strcmp(parent->GetName(),"edit_view")));
        const float edge=text ? scroll_limit+2048 : 2048;
#endif
        if (cmd.hViewToken != uint32(view->GetHandle()) || cmd.nSize > size-used ||
            cmd.nSize<sizeof(cmd) || (cmd.nSize&3)) return false;
        switch (cmd.nCmd) {
#ifdef CARIBE_SYLLABLE_APPS
        case DRC_SCROLL_VIEW: {
            static_assert(sizeof(GRndScrollView_s)==sizeof(cmd)+2*sizeof(float));
            if(!text || updating || cmd.nSize!=sizeof(GRndScrollView_s) ||
               (scrolled && scrolled!=view)) return false;
            // Dispatch happens after validating the whole batch. Project every
            // delta in order without changing the Layer on failed validation.
            float delta[2];
            memcpy(delta,p+sizeof(cmd),sizeof(delta));
            if(!scrolled) { scrolled=view; projected=view->GetScrollOffset(); }
            projected+=Point(delta[0],delta[1]);
            if(filename && (projected.y!=0 || projected.x < -2048)) return false;
            for(float v:{projected.x,projected.y})
                if(!(v>=-scroll_limit && v<=0) || v!=int(v)) return false;
            break;
        }
        case DRC_SET_PEN_POS:
            static_assert(offsetof(GRndSetPenPos_s,sPosition)==16);
            if(cmd.nSize!=sizeof(GRndSetPenPos_s) || p[sizeof(cmd)]!=0 ||
               !point_in_range(p+offsetof(GRndSetPenPos_s,sPosition),edge)) return false;
            break;
        case DRC_LINE32:
            if(!visible || cmd.nSize!=sizeof(GRndLine32_s) ||
               !point_in_range(p+offsetof(GRndLine32_s,sToPos),edge)) return false;
            break;
        case DRC_DRAW_STRING:
            static_assert(offsetof(GRndDrawString_s,zString)==caribe_label::string_payload);
            if(!visible || !caribe_label::plain(p,cmd.nSize,caribe_label::string_payload)) return false;
            break;
        case DRC_SET_FRAME: {
            static_assert(sizeof(GRndSetFrame_s)==sizeof(cmd)+4*sizeof(float));
            if(cmd.nSize!=sizeof(GRndSetFrame_s) || view==root || updating || !view->GetParent()) return false;
            if(!frames.resize(view,wire_rect(p+sizeof(cmd)))) return false;
            break;
        }
        case DRC_INVALIDATE_RECT:
            static_assert(sizeof(GRndInvalidateRect_s)==32);
            if(cmd.nSize!=sizeof(GRndInvalidateRect_s) || p[sizeof(cmd)]>1 ||
               !bounded(wire_rect(p+16),-2048,-2048,edge,edge)) return false;
            break;
#endif
        case DRC_SHOW_VIEW: {
#ifdef CARIBE_SYLLABLE_WIDGET
            // Visibility changes the entire subtree. Later commands need a new batch.
            if (i+1 != packet.nCount) return false;
#endif
            if (cmd.nSize != sizeof(GRndShowView_s) || updating || p[sizeof(cmd)] > 1) return false;
#ifdef CARIBE_SYLLABLE_APPS
            // A child can be explicitly hidden while its parent is still hidden.
            int local_hide=view->m_nHideCount-(view==root ? 0 : view->GetParent()->m_nHideCount);
            if(local_hide!=int(p[sizeof(cmd)])) return false;
#else
            if (bool(p[sizeof(cmd)]) == visible) return false;
#endif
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
            Rect bounds=boundsOf(view);
#ifdef CARIBE_SYLLABLE_APPS
            if(text) bounds-=scrolled==view ? projected : view->GetScrollOffset();
#endif
            if (!bounded(Rect(r[0],r[1],r[2],r[3]),bounds.left,bounds.top,bounds.right,bounds.bottom)) return false;
            break;
        }
#ifdef CARIBE_SYLLABLE_PNG
        case DRC_SET_DRAWING_MODE: {
            if(cmd.nSize!=sizeof(GRndSetDrawingMode_s)) return false;
            int mode; memcpy(&mode,p+sizeof(cmd),sizeof(mode));
#ifdef CARIBE_SYLLABLE_APPS
            if(mode==DM_OVER) break;
#endif
            if(mode!=DM_COPY && mode!=DM_BLEND) return false;
            break;
        }
        case DRC_DRAW_BITMAP: {
            if(cmd.nSize!=sizeof(GRndDrawBitmap_s) || !visible) return false;
            static_assert(sizeof(GRndDrawBitmap_s)==48);
            int token; float r[8];
            memcpy(&token,p+offsetof(GRndDrawBitmap_s,hBitmapToken),sizeof(token));
            memcpy(r,p+offsetof(GRndDrawBitmap_s,cSrcRect),sizeof(r));
            auto *bitmap=win.GetApp()->OwnedBitmap(token);
            Rect s(r[0],r[1],r[2],r[3]),d(r[4],r[5],r[6],r[7]);
            const Rect bounds=boundsOf(view);
            if(!bitmap || !bounded(s,0,0,bitmap->m_nWidth-1,bitmap->m_nHeight-1) ||
               !bounded(d,0,0,bounds.right,bounds.bottom) ||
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
            bool menu=false;
#ifdef CARIBE_SYLLABLE_APPS
            static_assert(DTF_UNDERLINES==0x200);
            menu=(win.GetFlags() & WND_SYSTEM)!=0;
#ifdef CARIBE_SYLLABLE_DESKTOP
            if(!menu && view->GetParent()==root && !strcmp(view->GetName(),"_menu_") &&
               win.GetApp()->GetName()=="application/x-vnd.syllable-AEdit") menu=true;
            if(!menu && win.GetFlags()==WND_SINGLEBUFFER &&
               win.GetApp()->GetName()=="application/x-vnd-DesktopPreferences" &&
               !strncmp(view->GetName(),"desktop_prefs_",14)) menu=true;
#endif
#endif
            if (!visible || !caribe_label::text(p,cmd.nSize,menu)) return false;
            float r[4]; memcpy(r,p+offsetof(GRndDrawText_s,cPos),sizeof(r));
            const Rect bounds=boundsOf(view);
            if (!bounded(Rect(r[0],r[1],r[2],r[3]),0,0,bounds.right,bounds.bottom)) return false;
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
#ifdef CARIBE_SYLLABLE_APPS
    trace.accepted=used==size && !updating;
#endif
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
    auto geometry_ok=[&]() {
#ifdef CARIBE_SYLLABLE_DESKTOP
        if(flags==(WND_NO_BORDER|WND_SINGLEBUFFER) && uint32(desktops)==ALL_DESKTOPS &&
           frame==Rect(0,0,799,30) && app->GetName()=="application/syllable-Dock") {
            for(auto *other=s_pcFirstApp;other;other=other->m_pcNext)
                for(auto *win:other->m_cWindows) if(win->GetFlags()==uint32(flags)) return false;
            return true;
        }
#endif
#ifdef CARIBE_SYLLABLE_APPS
        if(flags==(WND_NO_BORDER|WND_SYSTEM|WND_SINGLEBUFFER) && desktops==CURRENT_DESKTOP &&
           !strcmp(title,"menu") && bounded(frame,0,0,799,599) && frame.Width()>=16 &&
           frame.Width()<=360 && frame.Height()>=12 && frame.Height()<=480 &&
           (app->GetName()=="application/syllable-Dock" ||
#ifdef CARIBE_SYLLABLE_DESKTOP
            app->GetName()=="application/x-vnd.syllable-AEdit" ||
#endif
            app->GetName()=="application/x-vnd.syllable-FileBrowser")) return true;
#endif
#ifdef CARIBE_SYLLABLE_DESKTOP
        if(flags==(WND_NO_BORDER|WND_BACKMOST|WND_SINGLEBUFFER) && uint32(desktops)==ALL_DESKTOPS &&
           frame==Rect(0,0,799,599) && app->GetName()=="application/syllable-Desktop") {
            for(auto *other=s_pcFirstApp;other;other=other->m_pcNext)
                for(auto *win:other->m_cWindows) if(win->GetFlags() & WND_BACKMOST) return false;
            return true;
        }
#endif
        return flags==WND_SINGLEBUFFER && desktops==CURRENT_DESKTOP && bounded(frame,8,32,791,591) &&
               frame.Width()>=96 && frame.Width()<=512 && frame.Height()>=48 && frame.Height()<=384;
    };
    if (!app || peer.events <= 0 || peer.events == peer.reply ||
        req.FindInt32("event_port",&events) || events != peer.events) err = EPERM;
    else if (app->m_cWindows.size() >= 4) err = ENOSPC;
    else if (!req.FindString("title",&title) && *title && strlen(title) <= 63 &&
             caribe_width::utf8(reinterpret_cast<const uint8_t*>(title),strlen(title)) &&
             !req.FindPointer("user_obj",&cookie) && cookie &&
             !req.FindInt32("flags",&flags) && !req.FindInt32("desktop_mask",&desktops) &&
             !req.FindRect("frame",&frame) && geometry_ok()) {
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
#ifdef CARIBE_SYLLABLE_DESKTOP
    fprintf(stderr,"[AppServer] rejected window owner=%d error=%d\n",peer.pid,err);
#endif
    failure.AddInt32("error",-err);
    req.SendReply(&failure,(Handler*)nullptr,200000);
}

void SrvApplication::PollNativeWindows(bool shutdown) {
    // A key can return several render and paint-complete packets. Drain a
    // bounded burst per window so neither side waits on a full reverse queue.
#ifdef CARIBE_SYLLABLE_DESKTOP
    constexpr unsigned burst=6;
#else
    constexpr unsigned burst=1;
#endif
    static WR_Render_s packet;
    for (auto it=m_cWindows.begin(); it!=m_cWindows.end();) {
        auto current = it++;
        SrvWindow *win = *current;
        bool close = shutdown;
        Message close_req;
        bool ack_close = false;
#ifdef CARIBE_SYLLABLE_DESKTOP
        if (!close) caribe_tasks::observe(*win,false);
#endif
        for (unsigned i=0; !close && i<burst; ++i) {
            CaribePeer peer; uint32 code; size_t len;
            if (caribe_peer_receive(win->GetMsgPort(),&code,&packet,sizeof(packet),0,&len,&peer)) {
                if (errno != ENOENT) break;
                close = true; // XNU revoked the peer event anchor.
            } else if (peer.pid != m_hOwner) continue;
#ifdef CARIBE_SYLLABLE_WIDGET
            else if (code==WR_CREATE_VIEW || code==WR_DELETE_VIEW) {
                view_request(*win,code,&packet,len,peer);
            }
#ifdef CARIBE_SYLLABLE_APPS
#ifdef CARIBE_SYLLABLE_DESKTOP
            else if(code==WR_BEGIN_DRAG && !peer.events && caribe_peer_reply_matches(&packet,len,peer)) {
                Message request;
                if(!request.Unflatten(reinterpret_cast<const uint8*>(&packet),len) &&
                   request.GetCode()==WR_BEGIN_DRAG) win->DispatchMessage(&request);
            }
            else if(code==WR_SET_ICON) {
                if(!icon_request(*win,&packet,len,peer))
                    fprintf(stderr,"[AppServer] rejected icon owner=%d\n",peer.pid);
            }
#endif
            else if (code==WR_SET_TITLE || code==WR_MAKE_FOCUS || code==WR_SET_SIZE_LIMITS) {
                window_request(*win,code,&packet,len,peer);
            }
            else if (code==WR_WND_MOVE_REPLY && !len && !peer.events && !peer.reply &&
                     win->GetWndBorder() && win->GetWndBorder()->HasPendingSizeEvents()) {
                win->DispatchMessage(&packet,code);
                if(!win->GetWndBorder()->HasPendingSizeEvents()) {
                    const Rect frame=win->GetWndBorder()->GetFrame();
                    printf("[AppServer] frame acknowledged pid=%d border=%d,%d,%d,%d\n",
                           peer.pid,int(frame.left),int(frame.top),int(frame.right),int(frame.bottom));
                    fflush(stdout);
                }
            }
#endif
#endif
            else if (code == WR_RENDER) {
                if (render_ok(*win,packet,len,peer)) {
#ifdef CARIBE_SYLLABLE_DESKTOP
                    CaribeRenderBatch frame;
#endif
                    win->DispatchMessage(&packet,code);
                } else if (peer.reply > 0) {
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
#ifdef CARIBE_SYLLABLE_DESKTOP
            caribe_tasks::observe(*win,true);
#endif
            { Layers lock; m_cWindows.erase(current); delete win; }
            if (ack_close) {
                Message reply; reply.AddInt32("error",0); close_req.SendReply(&reply,(Handler*)nullptr,200000);
            }
        }
    }
}
