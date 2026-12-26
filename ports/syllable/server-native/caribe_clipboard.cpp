// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_clipboard.h"
#include "sapplication.h"
#include "clipboard.h"
#include <cerrno>
#include <cstdio>

namespace caribe_clipboard {
bool dispatch(uint32 code,void *wire,size_t size,const CaribePeer &peer) {
    using namespace os;
    if(code!=DR_SET_CLIPBOARD_DATA && code!=DR_GET_CLIPBOARD_DATA) return false;
    if(peer.reply<=0 || peer.events || peer.pid<=0 || !SrvApplication::FindApp(peer.pid)) return true;

    // The main AppServer loop serializes requests and synchronous copies.
    static DR_GetClipboardDataReply_s result;
    auto reply=[&](uint32 error,size_t bytes=0) {
        result.m_nOffset=0;
        result.m_nFragmentSize=result.m_nTotalSize=int(bytes);
        caribe_peer_send(peer.reply,error,&result,getHeader+bytes,200000,0,0);
        return true;
    };
    if(code==DR_SET_CLIPBOARD_DATA) {
        auto *request=static_cast<DR_SetClipboardData_s*>(wire);
        if(size<=setHeader || size>setHeader+maxMessage || request->m_hReply!=peer.reply ||
           memcmp(request->m_zName,name,sizeof(name)) || request->m_nOffset ||
           request->m_nTotalSize!=int(size-setHeader) ||
           request->m_nTotalSize!=request->m_nFragmentSize) return reply(EINVAL);
        Message incoming,clean(0);
        const char *value=nullptr;
        if(incoming.Unflatten(request->m_anBuffer,size-setHeader) || !text(incoming,&value) ||
           clean.AddString("text/plain",value)) return reply(EINVAL);
        const size_t n=clean.GetFlattenedSize();
        if(!n || n>maxMessage || clean.Flatten(result.m_anBuffer,n)) return reply(EINVAL);
        SrvClipboard::SetData(name,result.m_anBuffer,0,int(n),int(n));
        printf("[clipboard] set owner=%d bytes=%u\n",int(peer.pid),unsigned(strlen(value)));
        fflush(stdout);
        return reply(0);
    }
    auto *request=static_cast<DR_GetClipboardData_s*>(wire);
    if(size!=sizeof(*request) || request->m_hReply!=peer.reply ||
       memcmp(request->m_zName,name,sizeof(name))) return reply(EINVAL);
    int n=0;
    const uint8 *src=SrvClipboard::GetData(name,&n);
    if(n<0 || size_t(n)>maxMessage || (n && !src)) return reply(EIO);
    if(n) memcpy(result.m_anBuffer,src,n);
    printf("[clipboard] get owner=%d message=%d\n",int(peer.pid),n);
    fflush(stdout);
    return reply(0,n);
}
}
