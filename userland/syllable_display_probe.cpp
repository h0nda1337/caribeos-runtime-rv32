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
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

using namespace os;
// Standalone driver host: these are the real server types and registry, not the compositor.
static Array<SrvBitmap> registry;
Array<SrvBitmap> *g_pcBitmaps = &registry;
DisplayDriver *g_pcDispDrv = nullptr;
SrvBitmap *g_pcScreenBitmap = nullptr;
int g_nFrameBufferArea = -1;

#define REQUIRE(e) do { if (!(e)) { printf("[syllable-display] FAIL line=%d errno=%d\n", __LINE__, errno); return 1; } } while (0)

static bool area_stats(int fd, caribe_area_request &r) {
    r = {};
    r.abi = CARIBE_AREA_ABI;
    r.operation = CARIBE_AREA_STATS;
    return ioctl(fd, CARIBE_AREA_CALL, &r) == 0;
}

int main() {
    int gfx = open("/dev/caribe-graphics", O_RDWR | O_CLOEXEC);
    int ipc = open("/dev/caribe-ipc", O_RDWR | O_CLOEXEC);
    caribe_area_request base, live, done;
    caribe_gfx_stats before, after;
    REQUIRE(gfx >= 0 && ipc >= 0 && area_stats(ipc, base));
    REQUIRE(caribe_open_screen(g_pcDispDrv, g_pcScreenBitmap, g_nFrameBufferArea));
    auto *driver = g_pcDispDrv;
    auto *screen = g_pcScreenBitmap;
    REQUIRE(registry[screen->GetToken()] == screen);
    REQUIRE(!caribe_open_screen(g_pcDispDrv, g_pcScreenBitmap, g_nFrameBufferArea) && errno == EBUSY);
    screen_mode m;
    REQUIRE(driver->GetScreenModeCount() == 1 && !driver->GetScreenModeDesc(1, &m));
    REQUIRE(driver->GetScreenModeDesc(0, &m) && driver->SetScreenMode(m) == 0);
    REQUIRE(m.m_nWidth == 800 && m.m_nHeight == 600 && m.m_nBytesPerLine == 3200 && m.m_eColorSpace == CS_RGB32);
    m.m_nWidth--;
    REQUIRE(driver->SetScreenMode(m) < 0 && driver->GetCurrentScreenMode().m_nWidth == 800);
    AreaInfo_s view, backing;
    area_id owned = driver->Open();
    REQUIRE(owned >= 0 && owned != g_nFrameBufferArea && get_area_info(owned, &backing) == 0);
    REQUIRE(get_area_info(g_nFrameBufferArea, &view) == 0 && view.pAddress == screen->m_pRaster &&
            view.pAddress != backing.pAddress && driver->GetFramebufferOffset() == 0);
    REQUIRE(area_stats(ipc, live) && live.objects == base.objects+1 && live.views == base.views+2);
    REQUIRE(ioctl(gfx, CARIBE_GFX_GET_STATS, &before) == 0);
    IRect rect(90, 80, 153, 127);
    REQUIRE(driver->FillRect(screen, rect, Color32_s(23, 64, 91), DM_COPY));
    REQUIRE(driver->DrawLine(screen, rect, IPoint(80, 84), IPoint(170, 84), Color32_s(238, 179, 62), DM_COPY));
    // Dirty memory outside the next blit: scanout must retain the previously presented color.
    ((uint32*)view.pAddress)[110*800+140] = 0x12ee12;
    REQUIRE(driver->BltBitmap(screen, screen, IRect(90, 82, 125, 85), IRect(98, 83, 133, 86), DM_COPY, 255));
    REQUIRE(ioctl(gfx, CARIBE_GFX_GET_STATS, &after) == 0 && after.presents == before.presents+3 && after.blits == before.blits+3);
    REQUIRE((((uint32*)backing.pAddress)[85*800+100] & 0xffffff) == 0xeeb33e);
    // Off-screen drawing must not reach the native screen device.
    uint32 local[4] = {};
    auto *off = new SrvBitmap(2, 2, CS_RGB32, (uint8*)local, 8);
    REQUIRE(driver->FillRect(off, off->GetBounds(), Color32_s(1, 2, 3), DM_COPY));
    off->Release();
    REQUIRE((local[3] & 0xffffff) == 0x010203);
    REQUIRE(ioctl(gfx, CARIBE_GFX_GET_STATS, &after) == 0 && after.presents == before.presents+3 && after.blits == before.blits+3);
    screen->Release();
    g_pcScreenBitmap = nullptr;
    REQUIRE(get_area_info(g_nFrameBufferArea, &view) < 0 && get_area_info(owned, &backing) == 0);
    delete driver;
    g_pcDispDrv = nullptr;
    REQUIRE(area_stats(ipc, done) && done.views == base.views && done.objects == base.objects && done.pages == base.pages);
    REQUIRE(registry.GetTabCount() == 0);
    g_nFrameBufferArea = -1;
    // Leave precisely one free view. The driver's backing allocation succeeds,
    // but cloning the screen view must roll back that allocation before returning.
    area_id held[CARIBE_AREA_MAX_VIEWS];
    unsigned count = CARIBE_AREA_MAX_VIEWS-base.views-1;
    REQUIRE(count >= 1 && count < CARIBE_AREA_MAX_VIEWS);
    for (unsigned i = 0; i < count; ++i) {
        void *address = nullptr;
        held[i] = i ? clone_area("display slot", &address, AREA_READ, AREA_FULL_LOCK, held[0]) :
                      create_area("display slots", &address, 4096, AREA_READ, AREA_FULL_LOCK);
        REQUIRE(held[i] >= 0);
    }
    REQUIRE(area_stats(ipc, live) && live.views == CARIBE_AREA_MAX_VIEWS-1);
    REQUIRE(!caribe_open_screen(g_pcDispDrv, g_pcScreenBitmap, g_nFrameBufferArea) && errno == ENOSPC);
    REQUIRE(!g_pcDispDrv && !g_pcScreenBitmap && g_nFrameBufferArea == -1);
    REQUIRE(area_stats(ipc, done) && done.objects == live.objects && done.views == live.views &&
            done.pages == live.pages && done.allocations > live.allocations &&
            done.allocations-live.allocations == done.frees-live.frees);
    while (count) REQUIRE(delete_area(held[--count]) == 0);
    REQUIRE(area_stats(ipc, done) && done.objects == base.objects && done.views == base.views && done.pages == base.pages);
    REQUIRE(close(ipc) == 0 && close(gfx) == 0);
    puts("[syllable-display] clone ENOSPC: backing allocation reclaimed, no published bitmap PASS");
    puts("[syllable-display] SrvBitmap registered; object=1 views=2 fill/line/overlap=3 offscreen=0 released PASS");
    return 0;
}
