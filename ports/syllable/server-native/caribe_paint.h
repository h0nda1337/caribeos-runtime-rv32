// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <atomic>

namespace caribe_paint {
// Window event ports also carry input and view construction messages.
// Keep credits per window; never hold a layer pointer across a pump pass.
constexpr int limit=5;
inline std::atomic<unsigned> deferred{0},retries{0},passes{0};
inline std::atomic<bool> retry{false};
}
