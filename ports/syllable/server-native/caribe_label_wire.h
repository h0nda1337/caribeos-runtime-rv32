// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_font_wire.h"

namespace caribe_label {
// GRndDrawText_s ends in char[1] and three bytes of struct padding. Preserve
// the upstream sizeof(struct)+length-1 convention, rounded for the next RV32 header.
constexpr size_t payload = 36, string_payload=16;
inline bool plain(const uint8_t *p,size_t size,size_t offset) {
    if(!p || size<offset || offset<sizeof(int32_t)) return false;
    int32_t length;
    memcpy(&length,p+offset-sizeof(length),sizeof(length));
    if (length < 0 || length > 512 || size != ((offset+3+size_t(length)+3)&~size_t(3))) return false;
    const uint8_t *s=p+offset;
    if (!caribe_width::utf8(s,length)) return false;
    for (int i=0;i<length;++i)
        if (s[i]<32 || s[i]==127 || (s[i]==0xc2 && s[i+1]<0xa0)) return false;
    for (size_t i=offset+length;i<size;++i) if (p[i]) return false;
    return true;
}
inline bool text(const uint8_t *p, size_t size, bool menu=false) {
    if (!p || size < payload) return false;
    uint32_t flags;
    memcpy(&flags,p+28,sizeof(flags));
    constexpr uint32_t underlines=0x200U;
    if ((flags & ~(0x10fU | (menu ? underlines : 0U))) || (flags&3)==3 || (flags&12)==12 ||
        !plain(p,size,payload)) return false;
    if (flags & underlines) {
        int32_t length;
        memcpy(&length,p+payload-sizeof(length),sizeof(length));
        if (length && p[payload+length-1]=='_') return false;
    }
    return true;
}
}
