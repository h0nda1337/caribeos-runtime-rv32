// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#ifndef CARIBE_SYLLABLE_SERVER_RASTER_H
#define CARIBE_SYLLABLE_SERVER_RASTER_H

#include <atheos/types.h>

namespace caribe_raster {
// Source/destination rectangles must already be clipped to the same bitmap.
// Horizontal coordinates and width are in bytes; pitch includes row padding.
void move_rows(uint8 *raster, int pitch, int sx, int sy, int dx, int dy, int bytes, int rows);
void fill16(uint16 *dst, int mod, int w, int h, uint16 color);
}
#endif
