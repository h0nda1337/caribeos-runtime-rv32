// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_peer.h"
#include "caribe_document.h"
#include <util/typecodes.h>
#include <appserver/protocol.h>
#include <atheos/msgport.h>
#include <util/message.h>
#include <cstddef>
#include <cstring>
#include <memory>
#include <new>

namespace caribe_clipboard {
inline constexpr char name[]="__system_clipboard__";
inline constexpr size_t maxText=caribe_document::limit,maxMessage=4608;
inline constexpr size_t setHeader=offsetof(os::DR_SetClipboardData_s,m_anBuffer);
inline constexpr size_t getHeader=offsetof(os::DR_GetClipboardDataReply_s,m_anBuffer);
static_assert(setHeader+maxMessage<=8192 && getHeader+maxMessage<=8192);
bool dispatch(uint32 code,void *wire,size_t size,const CaribePeer &peer);

inline bool text(const os::Message &message,const char **out) {
    int count=0;
    const void *raw=nullptr;
    size_t n=0;
    if(message.CountNames()!=1 || message.GetNameInfo("text/plain",nullptr,&count) ||
       count!=1 || message.FindData("text/plain",os::T_STRING,&raw,&n) ||
       !raw || !n || n>maxText+1) return false;
    *out=static_cast<const char*>(raw);
    return (*out)[n-1]==0 && caribe_document::valid(*out,n-1);
}

// Preserve Syllable's DR wire layout. Only one complete message is allowed;
// the legacy 32 KiB fragment buffers do not fit on a Window worker's stack.
inline bool exchange(port_id server,port_id reply,os::Message &data,bool writing) {
    using namespace os;
    port_info info{};
    if(reply<=0 || get_port_info(server,&info)) return false;
    if(writing) {
        const size_t n=data.GetFlattenedSize();
        const char *value=nullptr;
        if(!n || n>maxMessage || !text(data,&value)) return false;
        std::unique_ptr<DR_SetClipboardData_s> req(new(std::nothrow) DR_SetClipboardData_s);
        if(!req) return false;
        memset(req.get(),0,setHeader);
        memcpy(req->m_zName,name,sizeof(name));
        req->m_hReply=reply;
        req->m_nTotalSize=req->m_nFragmentSize=int(n);
        if(data.Flatten(req->m_anBuffer,n) ||
           caribe_peer_send(server,DR_SET_CLIPBOARD_DATA,req.get(),setHeader+n,500000,0,reply)) return false;
    } else {
        DR_GetClipboardData_s req(name,reply);
        memset(req.m_zName+sizeof(name),0,sizeof(req.m_zName)-sizeof(name));
        if(caribe_peer_send(server,DR_GET_CLIPBOARD_DATA,&req,sizeof(req),500000,0,reply)) return false;
    }
    uint32 code=0;
    size_t size=0;
    CaribePeer peer{};
    std::unique_ptr<DR_GetClipboardDataReply_s> response(new(std::nothrow) DR_GetClipboardDataReply_s);
    if(!response || caribe_peer_receive(reply,&code,response.get(),getHeader+maxMessage,2000000,&size,&peer) ||
       code || peer.pid!=info.pi_owner || peer.events || peer.reply || size<getHeader ||
       response->m_nOffset || response->m_nTotalSize!=int(size-getHeader) ||
       response->m_nFragmentSize!=response->m_nTotalSize) return false;
    if(writing) return size==getHeader;
    data.MakeEmpty();
    if(size==getHeader) return true;
    const char *value=nullptr;
    return !data.Unflatten(response->m_anBuffer,size-getHeader) && text(data,&value);
}
}
