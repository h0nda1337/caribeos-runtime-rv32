// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_peer.h"
#include <atheos/msgport.h>
#include <util/application.h>
#include <cerrno>

template<class Request,class Reply>
static int caribe_bitmap_rpc(port_id channel,uint32 op,Request &request,Reply &reply,port_id *field=nullptr) {
    port_info server{};
    // The per-app port is private. Read the server PID from its published listener.
    if(get_port_info(os::Application::GetInstance()->GetServerPort(),&server)) return -errno;
    struct Port { port_id id; ~Port() { if(id>0) delete_port(id); } } port{caribe_peer_reply_port(channel)};
    if(port.id<=0) return -errno;
    if(field) *field=port.id;
    if(caribe_peer_send(channel,op,&request,sizeof(request),2000000,0,port.id)) return -errno;
    uint32 code; size_t len; CaribePeer peer;
    if(caribe_peer_receive(port.id,&code,&reply,sizeof(reply),2000000,&len,&peer)) return -errno;
    return code==0 && len==sizeof(reply) && peer.pid==server.pi_owner ? 0 : -EPROTO;
}
