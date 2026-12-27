// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <cstdlib>
#include <cstring>

namespace os { class Image; class StreamableIO; }
namespace caribe_wallpaper {
constexpr int Width=800,Height=600,Rows=75,Bands=Height/Rows;
static_assert(Bands*Rows==Height && Width*Rows*4<=256*1024);
inline bool enabled() {
    const char *value=getenv("CARIBE_WALLPAPER");
    return value && !strcmp(value,"1");
}
os::Image *load(os::StreamableIO &source);
}
