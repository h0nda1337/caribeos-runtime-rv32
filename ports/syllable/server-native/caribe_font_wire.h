// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

// The upstream AR_GET_STRING_WIDTHS request starts with three RV32 ints,
// then packed (length, UTF-8 bytes) entries, which can start unaligned.
namespace caribe_width {
constexpr int limit = 32;
constexpr size_t max_bytes = 4096;
struct Slice { const char *text; int32_t size; };
inline bool utf8(const uint8_t *p, size_t n) {
    while (n) {
        unsigned c = *p++; --n;
        if (c < 128) continue;
        unsigned more = c < 0xe0 ? 1 : c < 0xf0 ? 2 : 3;
        if (c < 0xc2 || c > 0xf4 || n < more ||
            (c == 0xe0 && *p < 0xa0) || (c == 0xed && *p >= 0xa0) ||
            (c == 0xf0 && *p < 0x90) || (c == 0xf4 && *p >= 0x90)) return false;
        n -= more;
        while (more--) if ((*p++ & 0xc0) != 0x80) return false;
    }
    return true;
}
struct Extent { int32_t flags, width; };
struct Fit { int32_t width, includeLast; };
inline bool parse(const void *bytes, size_t n, int32_t expected_reply,
                  int32_t &font, int32_t &count, Slice (&slices)[limit], Extent *extent=nullptr,
                  Fit *fit=nullptr) {
    int32_t h[3];
    if (!bytes || n < sizeof(h) || n > max_bytes || expected_reply <= 0) return false;
    memcpy(h, bytes, sizeof(h));
    if (h[0] != expected_reply || h[1] <= 0 || h[2] < 1 || h[2] > limit) return false;
    const auto *p = static_cast<const uint8_t *>(bytes) + sizeof(h);
    n -= sizeof(h);
    if (fit) {
        static_assert(sizeof(Fit)==8);
        if (extent || n<sizeof(Fit)) return false;
        memcpy(fit,p,sizeof(Fit));
        if (fit->width<0 || fit->width>8192 || (fit->includeLast!=0 && fit->includeLast!=1)) return false;
        p+=sizeof(Fit); n-=sizeof(Fit);
    } else if (extent) {
        static_assert(sizeof(Extent)==8);
        if(n<sizeof(Extent)) return false;
        memcpy(extent,p,sizeof(Extent));
        if(extent->flags!=0 || extent->width < -1 || extent->width>8192) return false;
        p+=sizeof(Extent); n-=sizeof(Extent);
    }
    for (int i=0; i<h[2]; ++i) {
        int32_t size;
        if (n < sizeof(size)) return false;
        memcpy(&size, p, sizeof(size)); p += sizeof(size); n -= sizeof(size);
        if (size < 0 || size_t(size) > n || !utf8(p, size)) return false;
        slices[i] = {reinterpret_cast<const char *>(p), size};
        p += size; n -= size;
    }
    font = h[1]; count = h[2];
    return n == 0;
}
}
