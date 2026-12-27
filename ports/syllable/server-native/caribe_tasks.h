// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_peer.h"

class SrvWindow;

namespace caribe_tasks {
constexpr uint32 Attach=0x43544154;
constexpr uint32 Reveal=0x43545256;
constexpr uint32 BindBrowser=0x43544252,BindEditor=0x43544544;
constexpr uint32 WindowEvent=10006; // Checked against DOCK_WINDOW_EV in Dock.cpp.

// These entry points run on the AppServer controller, never an app worker.
SrvWindow *attached_dock();
bool drag_source(SrvWindow &window);
bool drop_target(SrvWindow &window);
SrvWindow *resolve_reveal(const CaribePeer &peer,const void *data,size_t bytes);
bool dispatch(uint32 code,const void *data,size_t bytes,const CaribePeer &peer);
void observe(SrvWindow &window,bool closing);
void drain();
}
