// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_session.h"
#include "caribe_surface.h"
#include "bitmap.h"
#include "sapplication.h"
#include "swindow.h"
#include <gui/bitmap.h>
#include <cstdlib>
#include <cstdio>

namespace caribe_buffer {
// Only the window border owns the raster. The registered client cannot clone
// the server's private view, even with a valid application surface channel.
inline SrvBitmap *allocate(SrvWindow &window,int width,int height) {
    if(width<1 || width>820 || height<1 || height>640 || !window.GetApp()) return nullptr;
    const uint32_t stride=width*4;
    const uint32_t size=(stride*height+4095U)&~4095U;
    if(size>CARIBE_AREA_MAX_PAGES*4096U) return nullptr;
    caribe_area_request r{};
    r.abi=CARIBE_AREA_ABI;
    r.operation=CARIBE_SURFACE_BACKBUFFER;
    r.id=window.GetApp()->GetReqPort();
    r.protection=AREA_READ|AREA_WRITE;
    r.size=size;
    memcpy(r.name,"window",sizeof("window"));
    if(caribe_surface::call(r)) {
        caribe_session::record("[buffer] direct owner=%d size=%dx%d error=%d\n",
                               window.GetApp()->GetOwner(),width,height,errno);
        return nullptr;
    }
    try {
        auto *bmp=new SrvBitmap(width,height,os::CS_RGB32,
                                reinterpret_cast<uint8*>(uintptr_t(r.address)),stride);
        bmp->m_hArea=r.id;
        bmp->m_bCaribeSurface=true;
        bmp->m_nFlags=os::Bitmap::NO_ALPHA_CHANNEL;
        caribe_session::record("[buffer] private owner=%d size=%dx%d pages=%u\n",
                               window.GetApp()->GetOwner(),width,height,size/4096U);
        return bmp;
    } catch(...) {
        caribe_surface::release(r.id);
        throw;
    }
}
}
