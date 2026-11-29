// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_peer.h"
#include <appserver/protocol.h>
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <gui/font.h>
#include <gui/view.h>
#include <gui/window.h>
#include <util/application.h>
#include <util/message.h>
#include <util/messenger.h>
#include <cstdio>
#include <stdexcept>
#include <unistd.h>

using namespace os;
namespace {
struct Port {
    port_id id;
    ~Port() { if (id > 0) delete_port(id); }
};
struct Batch {
    WR_Render_s packet{};
    size_t used = 0;
    explicit Batch(int top) { packet.m_hTopView = top; }
    template<class T> void add(T cmd, uint32 code) {
        if (used+sizeof(cmd)>sizeof(packet.aBuffer)) throw std::runtime_error("render length");
        GRndHeader_s h{code,sizeof(cmd),uint32(packet.m_hTopView)};
        memcpy(packet.aBuffer+used,&cmd,sizeof(cmd));
        memcpy(packet.aBuffer+used,&h,sizeof(h));
        used += sizeof(cmd);
        ++packet.nCount;
    }
    bool sync(port_id channel, int server, bool expect_error=false) {
        Port ack{caribe_peer_reply_port(channel)};
        if (ack.id <= 0) return false;
        packet.hReply = ack.id;
        uint32 code; size_t len; CaribePeer from; int32 result;
        return !caribe_peer_send(channel,WR_RENDER,&packet,12+used,2000000,0,ack.id) &&
               !caribe_peer_receive(ack.id,&code,&result,sizeof(result),2000000,&len,&from) &&
               !code && from.pid == server && (expect_error ? len==4 && result==-EINVAL : !len);
    }
};
int run(bool abandon) {
    Application app("application/caribe-window-scene");
    View view(Rect(0,0,239,127),"scene");
    Port events{caribe_peer_reply_port(app.GetServerPort())};
    port_info srv{};
    if (events.id<=0 || !view.GetFont() || get_port_info(app.GetServerPort(),&srv)) return 1;
    Message req(AR_OPEN_WINDOW), response;
    if (req.AddInt32("event_port",events.id) || req.AddPointer("user_obj",&view) ||
        req.AddString("title","CaribeOS") || req.AddInt32("flags",WND_SINGLEBUFFER) ||
        req.AddInt32("desktop_mask",CURRENT_DESKTOP) || req.AddRect("frame",Rect(144,128,383,255)) ||
        Messenger(app.GetServerPort()).SendMessage(&req,&response,2000000,2000000)) return 2;
    int32 top, cmd, error;
    if (response.FindInt32("error",&error) || error || response.FindInt32("cmd_port",&cmd) || cmd<=0 ||
        response.FindInt32("top_view",&top) || top<0) return 3;
    Batch invalid(top); invalid.packet.nCount=1;
    if (!invalid.sync(cmd,srv.pi_owner,true)) return 4;
    Batch show(top);
    GRndSetFont_s font{}; font.hFontID=view.GetFont()->GetFontID();
    show.add(font,DRC_SET_FONT);
    GRndShowView_s visible{}; visible.bVisible=true;
    show.add(visible,DRC_SHOW_VIEW);
    if (!show.sync(cmd,srv.pi_owner)) return 5;
    bool painted=false;
    for (int i=0;i<8 && !painted;++i) {
        alignas(uint32) uint8 wire[8192];
        uint32 code; size_t len; CaribePeer peer;
        if (caribe_peer_receive(events.id,&code,wire,sizeof(wire),2000000,&len,&peer) || peer.pid!=srv.pi_owner) return 6;
        if (code!=M_PAINT) continue;
        Message paint; void *cookie=nullptr; Rect damage;
        if (paint.Unflatten(wire,len) || paint.GetCode()!=M_PAINT || paint.FindPointer("_widget",&cookie) ||
            cookie!=&view || paint.FindRect("_rect",&damage) || !damage.IsValid()) return 7;
        Batch draw(top); GRndHeader_s header{};
        draw.add(header,DRC_BEGIN_UPDATE);
        GRndFillRect32_s fill{};
        fill.sRect=Rect(0,0,239,127); fill.sColor=Color32_s(30,125,144,255); draw.add(fill,DRC_FILL_RECT32);
        fill.sRect=Rect(24,28,93,67); fill.sColor=Color32_s(235,190,72,255); draw.add(fill,DRC_FILL_RECT32);
        draw.add(header,DRC_END_UPDATE);
        if (!draw.sync(cmd,srv.pi_owner) || send_msg_x(cmd,WR_PAINT_FINISHED,nullptr,0,2000000)) return 8;
        Batch fence(top);
        if (!fence.sync(cmd,srv.pi_owner)) return 9;
        painted=true;
    }
    if (!painted) return 10;
    printf("[syllable-window] client=%d server=%d channel=%d layer=%d paint=1 malformed=1 ready\n",
           int(getpid()),int(srv.pi_owner),cmd,top); fflush(stdout);
    if (abandon) _exit(0);
    char line[16];
    if (!fgets(line,sizeof(line),stdin) || strcmp(line,"close\n")) return 11;
    Message close(AR_CLOSE_WINDOW), closed;
    if (close.AddInt32("top_view",top) || Messenger(cmd).SendMessage(&close,&closed,2000000,2000000) ||
        closed.FindInt32("error",&error) || error) return 12;
    if (send_msg_x(cmd,WR_PAINT_FINISHED,nullptr,0,0)!=-1 || errno!=ENOENT) return 13;
    puts("[syllable-window] close acknowledged; channel revoked PASS");
    return 0;
}
}
int main(int argc,char **argv) try {
    int rc=run(argc==2 && !strcmp(argv[1],"abandon"));
    if (rc) fprintf(stderr,"[syllable-window] failed step=%d errno=%d\n",rc,errno);
    return rc;
} catch (const std::exception &e) { fprintf(stderr,"[syllable-window] %s\n",e.what()); return 14; }
