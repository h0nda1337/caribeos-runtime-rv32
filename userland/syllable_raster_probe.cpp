// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_raster.h"
#include "ddriver.h"
#include "uapi/caribe_graphics.h"
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static bool check_moves(unsigned &count)
{
    enum { pitch = 23, rows = 7 };
    uint8 before[pitch * rows], actual[sizeof before], expected[sizeof before];
    for (unsigned i = 0; i < sizeof before; ++i) before[i] = (uint8)(i * 29 + 17);
    for (int width : {1, 2, 3, 4, 7, 8, 11})
        for (int sx = 0; sx < 8; ++sx) for (int dx = 0; dx < 8; ++dx)
            for (int sy = 0; sy < 4; ++sy) for (int dy = 0; dy < 4; ++dy) {
                memcpy(actual, before, sizeof actual);
                memcpy(expected, before, sizeof expected);
                for (int y = 0; y < 4; ++y)
                    memcpy(expected + (dy+y)*pitch+dx, before + (sy+y)*pitch+sx, width);
                caribe_raster::move_rows(actual, pitch, sx, sy, dx, dy, width, 4);
                if (memcmp(expected, actual, sizeof actual)) return false;
                ++count;
            }
    return true;
}

static bool check_fill()
{
    alignas(4) uint16 pixels[3*9] = {};
    caribe_raster::fill16(pixels+1, 4, 5, 3, 0xe713);
    for (int i = 0; i < 27; ++i)
        if (pixels[i] != (i%9 >= 1 && i%9 <= 5 ? 0xe713 : 0)) return false;
    return true;
}

static bool check_clip()
{
    os::IRect rect(0, 0, 63, 47);
    int x1 = -9, y1 = 5, x2 = 72, y2 = 5;
    if (!DisplayDriver::ClipLine(rect, &x1, &y1, &x2, &y2) ||
        x1 != 0 || y1 != 5 || x2 != 63 || y2 != 5) return false;
    y1 = y2 = -1;
    return !DisplayDriver::ClipLine(rect, &x1, &y1, &x2, &y2);
}

// A small diagnostic tile, not a desktop or an AppServer session.
static bool present_tile()
{
    static uint32 tile[48][64];
    for (unsigned y = 0; y < 48; ++y) for (unsigned x = 0; x < 64; ++x)
        tile[y][x] = ((x*3+1)<<16) | ((y*5+2)<<8) | (x^y);
    caribe_raster::move_rows((uint8*)tile, sizeof tile[0], 0, 0, 7*4, 9, 48*4, 32);
    int fd = open("/dev/caribe-graphics", O_RDWR | O_CLOEXEC);
    if (fd < 0) return false;
    caribe_gfx_mode mode = {};
    caribe_gfx_stats before = {}, after = {};
    caribe_gfx_blit blit = {CARIBE_GFX_ABI, 20, 30, 64, 48, sizeof tile[0],
                            (uint32)(uintptr_t)tile, 0};
    bool ok = ioctl(fd, CARIBE_GFX_GET_MODE, &mode) == 0 &&
              mode.abi == CARIBE_GFX_ABI && mode.format == CARIBE_GFX_FORMAT_XRGB8888 &&
              mode.width >= 84 && mode.height >= 78 &&
              ioctl(fd, CARIBE_GFX_GET_STATS, &before) == 0 &&
              ioctl(fd, CARIBE_GFX_BLIT, &blit) == 0 && ioctl(fd, CARIBE_GFX_PRESENT, 0) == 0 &&
              ioctl(fd, CARIBE_GFX_GET_STATS, &after) == 0 &&
              after.blits == before.blits+1 && after.presents == before.presents+1;
    return close(fd) == 0 && ok;
}

int main()
{
    unsigned n = 0;
    if (!check_moves(n)) return 1;
    if (!check_fill()) return 2;
    if (!check_clip()) return 3;
    if (!present_tile()) return 4;
    printf("[syllable-raster] overlap=%u padded-rgb565=ok clip=ok blit=1 present=1 PASS\n", n);
    return 0;
}
