/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Atomic publish of an unnamed Work file on XNU RV32.
 */
#ifndef CARIBE_WORK_H
#define CARIBE_WORK_H
#include <stdint.h>

#define CARIBE_WORK_ABI 0x00010000U
#define CARIBE_WORK_PUBLISH 0x40505701U

/* Zero identity = create only. Otherwise match the previous fstat snapshot.
 * The name is a single NUL-terminated component, never a path. */
struct caribe_work_publish {
    uint32_t abi, expected_ino;
    uint64_t expected_mtime_ns;
    char name[64];
};
typedef char caribe_work_publish_size[(sizeof(struct caribe_work_publish) == 80) ? 1 : -1];
#endif
