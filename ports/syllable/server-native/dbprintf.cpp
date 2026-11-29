// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/kdebug.h>
#include <stdarg.h>
#include <stdio.h>
#include <errno.h>
#include <unistd.h>

// No shared FILE state: format on the caller's stack and write to stderr.
extern "C" int dbprintf(const char *format, ...) {
    char buf[1024];
    va_list args;
    va_start(args, format);
    int length = vsnprintf(buf, sizeof(buf), format, args);
    va_end(args);
    if (length < 0) return -1;
    size_t size = size_t(length) < sizeof(buf) ? size_t(length) : sizeof(buf)-1;
    for (size_t offset = 0; offset < size;) {
        ssize_t n = write(STDERR_FILENO, buf+offset, size-offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        offset += size_t(n);
    }
    return int(size);
}
