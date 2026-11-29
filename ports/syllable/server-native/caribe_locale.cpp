// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_locale.h"
#include <util/settings.h>
#include <cerrno>
#include <cstdio>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace {
bool read_at(int fd, void *data, size_t size, off_t offset) {
    auto bytes = static_cast<unsigned char *>(data);
    while (size) {
        ssize_t n = pread(fd, bytes, size, offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        bytes += n; size -= n; offset += n;
    }
    return true;
}
}

bool caribe_read_locale_preferences(const char *home, os::Message &out) {
    if (!home || !*home) return false;
    char path[1024];
    int n = snprintf(path, sizeof(path), "%s/Settings/System/Locale", home);
    if (n < 0 || size_t(n) >= sizeof(path)) return false;
    struct Descriptor {
        int fd;
        ~Descriptor() { if (fd >= 0) close(fd); }
    } file{open(path, O_RDONLY | O_CLOEXEC)};
    // The native image has a read-only POSIX fd interface. The on-disk layout
    // is the Syllable Settings header followed by a flattened original Message.
    struct { uint32 magic, offset, version, size; } h;
    static_assert(sizeof(h) == 16);
    struct stat st{};
    if (file.fd < 0 || fstat(file.fd, &st) || !S_ISREG(st.st_mode) || st.st_size < 16 ||
        !read_at(file.fd, &h, sizeof(h), 0) || h.magic != SETTINGS_MAGIC ||
        h.version > SETTINGS_VERSION || h.offset < sizeof(h) || h.size == 0 || h.size > 8192 ||
        uint64_t(h.offset) + h.size > uint64_t(st.st_size)) return false;
    std::vector<unsigned char> data(h.size);
    return read_at(file.fd, data.data(), h.size, h.offset) && !out.Unflatten(data.data(), data.size());
}
