// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_display.h"
#include "bitmap.h"
#include <gui/bitmap.h>
#include <atheos/areas.h>
#include <uapi/caribe_graphics.h>
#include <uapi/caribe_area.h>
#include <errno.h>
#include <fcntl.h>
#include <cstdio>
#include <memory>
#include <sys/ioctl.h>
#include <unistd.h>

using namespace os;

#ifdef CARIBE_SYLLABLE_DESKTOP
// Only the AppServer controller can submit display ioctls. Nested dispatch
// joins the same frame; drawing outside WR_RENDER remains synchronous.
namespace {
unsigned render_depth, pending_blits;
int pending_fd;
bool reported_batch;
}

CaribeRenderBatch::CaribeRenderBatch() { ++render_depth; }

CaribeRenderBatch::~CaribeRenderBatch() {
    if (--render_depth || !pending_blits) return;
    const unsigned blits = pending_blits;
    pending_blits = 0;
    if (ioctl(pending_fd, CARIBE_GFX_PRESENT, 0) < 0)
        dbprintf("AppServer: native scanout failed (errno %d)\n", errno);
    else if (blits >= 8 && !reported_batch) {
        reported_batch = true;
        printf("[AppServer] WR_RENDER blits=%u presents=1\n", blits);
        fflush(stdout);
    }
}
#endif

namespace {
screen_mode fixed_mode(int w, int h, int pitch, color_space cs) {
    screen_mode m(w, h, pitch, cs, w ? 60.0f : 0.0f);
    m.m_vHPos = m.m_vVPos = m.m_vHSize = m.m_vVSize = 0.0f;
    return m;
}

class CaribeDisplay final : public DisplayDriver {
    int fd = -1;
    area_id backing = -1, screen_view = -1;
    void *raster = nullptr;
    screen_mode mode = fixed_mode(0, 0, 0, CS_NO_COLOR_SPACE);
public:
    ~CaribeDisplay() override { Close(); }
    area_id Open() override {
        if (backing >= 0) return backing;
        fd = open("/dev/caribe-graphics", O_RDWR | O_CLOEXEC);
        if (fd < 0) return -1;
        caribe_gfx_mode gfx = {};
        if (ioctl(fd, CARIBE_GFX_GET_MODE, &gfx) == 0) {
            if (gfx.abi == CARIBE_GFX_ABI && gfx.format == CARIBE_GFX_FORMAT_XRGB8888 &&
                gfx.width && gfx.height && gfx.width <= INT_MAX/4 &&
                gfx.stride >= gfx.width*4 && !(gfx.stride & 3) &&
                uint64_t(gfx.stride)*gfx.height <= CARIBE_AREA_MAX_PAGES*4096U) {
                backing = create_area("AppServer scanout", &raster, gfx.stride*gfx.height,
                                      AREA_READ | AREA_WRITE, AREA_FULL_LOCK);
                if (backing >= 0) {
                    mode = fixed_mode(gfx.width, gfx.height, gfx.stride, CS_RGB32);
                    return backing;
                }
            } else errno = ENOTSUP;
        }
        int error = errno;
        Close();
        errno = error;
        return -1;
    }
    void Close() override {
        if (backing >= 0) delete_area(backing);
        if (fd >= 0) close(fd);
        fd = backing = screen_view = -1;
        raster = nullptr;
        mode = fixed_mode(0, 0, 0, CS_NO_COLOR_SPACE);
    }
    int GetScreenModeCount() override { return backing >= 0 ? 1 : 0; }
    bool GetScreenModeDesc(int i, screen_mode *m) override {
        if (!m || i || backing < 0) return false;
        *m = mode;
        return true;
    }
    int SetScreenMode(screen_mode m) override {
        if (backing < 0 || m.m_nWidth != mode.m_nWidth || m.m_nHeight != mode.m_nHeight ||
            m.m_eColorSpace != mode.m_eColorSpace || m.m_vRefreshRate != mode.m_vRefreshRate) {
            errno = ENOTSUP;
            return -1;
        }
        return 0;
    }
    screen_mode GetCurrentScreenMode() override { return mode; }
    SrvBitmap *make_screen() {
        void *pixels = nullptr;
        screen_view = clone_area("AppServer screen bitmap", &pixels, AREA_READ | AREA_WRITE,
                                 AREA_FULL_LOCK, backing);
        if (screen_view < 0) return nullptr;
        try {
            auto *bmp = new SrvBitmap(mode.m_nWidth, mode.m_nHeight, CS_RGB32,
                                      static_cast<uint8*>(pixels), mode.m_nBytesPerLine);
            bmp->m_pcDriver = this;
            bmp->m_bVideoMem = true;
            bmp->m_nFlags = Bitmap::NO_ALPHA_CHANNEL;
            bmp->m_hArea = screen_view; // SrvBitmap releases this view, never the driver view.
            return bmp;
        } catch (...) {
            delete_area(screen_view);
            screen_view = -1;
            throw;
        }
    }
    void UnlockBitmap(SrvBitmap *dst, SrvBitmap *, IRect, IRect damage) override {
        if (!dst || backing < 0 || dst->m_pcDriver != this || dst->m_hArea != screen_view) return;
        damage &= IRect(0, 0, mode.m_nWidth-1, mode.m_nHeight-1);
        if (!damage.IsValid()) return;
        auto *start = static_cast<uint8*>(raster) + damage.top*mode.m_nBytesPerLine + damage.left*4;
        caribe_gfx_blit b = {CARIBE_GFX_ABI, uint32(damage.left), uint32(damage.top),
            uint32(damage.Width()+1), uint32(damage.Height()+1), uint32(mode.m_nBytesPerLine),
            uint32(reinterpret_cast<uintptr_t>(start)), 0};
        if (ioctl(fd, CARIBE_GFX_BLIT, &b) < 0) {
            dbprintf("AppServer: native scanout failed (errno %d)\n", errno);
            return;
        }
#ifdef CARIBE_SYLLABLE_DESKTOP
        if (render_depth) {
            pending_fd = fd;
            ++pending_blits;
            return;
        }
#endif
        if (ioctl(fd, CARIBE_GFX_PRESENT, 0) < 0)
            dbprintf("AppServer: native scanout failed (errno %d)\n", errno);
    }
};
}

bool caribe_open_screen(DisplayDriver *&driver, SrvBitmap *&screen, area_id &area) {
    if (driver || screen || area >= 0) { errno = EBUSY; return false; }
    if (!g_pcBitmaps) { errno = EINVAL; return false; }
    try {
        std::unique_ptr<CaribeDisplay> candidate(new CaribeDisplay);
        if (candidate->Open() < 0) return false;
        SrvBitmap *bitmap = candidate->make_screen();
        if (!bitmap) {
            int error = errno;
            candidate.reset();
            errno = error;
            return false;
        }
        area = bitmap->m_hArea;
        screen = bitmap;
        driver = candidate.release();
        return true;
    } catch (const std::bad_alloc &) {
        errno = ENOMEM;
        return false;
    }
}
