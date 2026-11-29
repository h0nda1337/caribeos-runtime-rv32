// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_font_wire.h"

namespace caribe_label {
// GRndDrawText_s ends in char[1] and three bytes of struct padding. Preserve
// the upstream sizeof(struct)+length-1 convention, rounded for the next RV32 header.
constexpr size_t payload = 36;
inline bool text(const uint8_t *p, size_t size) {
    if (size < payload) return false;
    uint32_t flags; int32_t length;
    memcpy(&flags,p+28,sizeof(flags));
    memcpy(&length,p+32,sizeof(length));
    if (length < 0 || length > 512 || size != ((payload+3+size_t(length)+3)&~size_t(3))) return false;
    // Plain single-line labels; soft wrapping, mnemonics and escape runs are separate protocols.
    if ((flags & ~0x10fU) || (flags&3)==3 || (flags&12)==12) return false;
    const uint8_t *s=p+payload;
    if (!caribe_width::utf8(s,length)) return false;
    for (int i=0;i<length;++i)
        if (s[i]<32 || s[i]==127 || (s[i]==0xc2 && s[i+1]<0xa0)) return false;
    for (size_t i=payload+length;i<size;++i) if (p[i]) return false;
    return true;
}
}
