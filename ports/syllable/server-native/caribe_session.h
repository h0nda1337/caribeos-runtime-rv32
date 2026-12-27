// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_peer.h"
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <climits>
#include <stdexcept>
#include <unistd.h>

namespace caribe_session {
enum : uint32 { Ready=0x43535244, Open=0x43534f50, Logout=0x43534c47, About=0x43534142,
                Terminal=0x4353544d, Edit=0x43534544 };
constexpr size_t MaxPath=256;
// Controller only. Keep the newline inside the same bounded console write
// even when a document name exceeds musl's temporary stdio buffer.
inline void record(const char *format,...) __attribute__((format(printf,1,2)));
inline void record(const char *format,...) {
    char line[384];
    va_list args;
    va_start(args,format);
    int n=vsnprintf(line,sizeof(line),format,args);
    va_end(args);
    if(n>0 && size_t(n)<sizeof(line)) (void)write(STDOUT_FILENO,line,size_t(n));
}
inline port_id listener() {
    const char *value=getenv("CARIBE_SESSION_PORT");
    if(!value || !*value) return -1;
    char *end=nullptr;
    long id=strtol(value,&end,10);
    return end && !*end && id>0 && id<INT_MAX ? port_id(id) : -1;
}
inline bool compose() {
    const char *value=getenv("CARIBE_COMPOSE");
    return value && !strcmp(value,"1");
}
inline bool studio() {
    const char *value=getenv("CARIBE_STUDIO");
    return value && !strcmp(value,"1") && listener()>0;
}
inline void ready(port_id events) {
    if(events<=0 || caribe_peer_send(listener(),Ready,nullptr,0,200000,events,0))
        throw std::runtime_error("cannot register session participant");
}
inline bool open(const char *path) {
    if(!path || *path!='/' || strlen(path)>=MaxPath) return false;
    return !caribe_peer_send(listener(),Open,path,strlen(path)+1,200000,0,0);
}
inline bool logout() {
    return !caribe_peer_send(listener(),Logout,nullptr,0,200000,0,0);
}
inline bool about() {
    return !caribe_peer_send(listener(),About,nullptr,0,200000,0,0);
}
inline bool terminal() {
    return !caribe_peer_send(listener(),Terminal,nullptr,0,200000,0,0);
}
inline bool edit(const char *path=nullptr) {
    if(path && (*path!='/' || strlen(path)>=MaxPath)) return false;
    return !caribe_peer_send(listener(),Edit,path,path ? strlen(path)+1 : 0,200000,0,0);
}
}
