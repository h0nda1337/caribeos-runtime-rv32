// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#ifndef CARIBE_SYLLABLE_DISPLAY_H
#define CARIBE_SYLLABLE_DISPLAY_H

#include "ddriver.h"

// On success the caller owns the driver and one Resource reference to screen.
// The published area is the bitmap's view; release the bitmap before the driver.
bool caribe_open_screen(DisplayDriver *&driver, SrvBitmap *&screen, area_id &area);
#endif
