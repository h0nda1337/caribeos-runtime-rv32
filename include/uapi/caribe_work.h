/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Atomic Work directory operations on XNU RV32.
 */
#ifndef CARIBE_WORK_H
#define CARIBE_WORK_H
#include <stdint.h>

#define CARIBE_WORK_ABI 0x00010000U
#define CARIBE_WORK_PUBLISH 0x40505701U
#define CARIBE_WORK_MOVE 0x40905702U
#define CARIBE_WORK_REMOVE 0x40505703U

/* Zero identity = create only. Otherwise match the previous fstat snapshot.
 * The name is a single NUL-terminated component, never a path. */
struct caribe_work_publish {
    uint32_t abi, expected_ino;
    uint64_t expected_mtime_ns;
    char name[64];
};
typedef char caribe_work_publish_size[(sizeof(struct caribe_work_publish) == 80) ? 1 : -1];

/* Both commands take an open Work directory descriptor and a nonzero
 * source identity. REMOVE takes caribe_work_publish; MOVE requires the
 * extra component and never overwrites an existing name. */
struct caribe_work_move {
    struct caribe_work_publish source;
    char destination[64];
};
typedef char caribe_work_move_size[(sizeof(struct caribe_work_move) == 144) ? 1 : -1];
#endif
