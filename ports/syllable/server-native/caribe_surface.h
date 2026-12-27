// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <atheos/areas.h>
#include <uapi/caribe_area.h>
#include <cerrno>
#include <cstring>

namespace caribe_surface {
inline int call(caribe_area_request &request) {
    register uintptr_t a0 asm("a0") = uintptr_t(&request);
    register uintptr_t a7 asm("a7") = CARIBE_SURFACE_ECALL;
    asm volatile("ecall" : "+r"(a0) : "r"(a7) : "a1", "memory");
    if (int32_t(a0)<0) { errno=-int32_t(a0); return -1; }
    return 0;
}
inline int release(area_id view) {
    caribe_area_request r{};
    r.abi=CARIBE_AREA_ABI; r.operation=CARIBE_AREA_DELETE; r.id=view;
    return call(r);
}
inline area_id map(port_id channel, area_id source, unsigned bytes, void **pixels) {
    if (!bytes || bytes>CARIBE_SURFACE_MAX_BYTES || channel<=0 || !pixels) { errno=EINVAL; return -1; }
    caribe_area_request r{};
    r.abi=CARIBE_AREA_ABI;
    r.operation=source<0 ? CARIBE_AREA_CREATE : CARIBE_AREA_CLONE;
    r.id=channel; r.source=source<0 ? 0 : source;
    r.protection=AREA_READ | AREA_WRITE;
    r.size=(bytes+4095U)&~4095U;
    memcpy(r.name,"bitmap",sizeof("bitmap"));
    if (call(r)) return -1;
    *pixels=reinterpret_cast<void*>(uintptr_t(r.address));
    return area_id(r.id);
}
inline int stats(caribe_area_request &r) {
    r={}; r.abi=CARIBE_AREA_ABI; r.operation=CARIBE_AREA_STATS;
    return call(r);
}
inline int backbuffer_stats(caribe_area_request &r) {
    r={}; r.abi=CARIBE_AREA_ABI; r.operation=CARIBE_SURFACE_BACKBUFFER_STATS;
    return call(r);
}
inline int local_stats(caribe_area_request &r) {
    r={}; r.abi=CARIBE_AREA_ABI; r.operation=CARIBE_SURFACE_LOCAL_STATS;
    return call(r);
}
}
