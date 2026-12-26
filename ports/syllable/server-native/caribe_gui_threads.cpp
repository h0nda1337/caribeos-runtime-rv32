// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/threads.h>
#include "heap_runtime.h"
#include <atomic>
#include <cstdio>
#include <unistd.h>

extern "C" thread_id __real_spawn_thread(const char *,void *,int,int,void *);

// Syllable's native workers bypass pthread_create. The controller must put
// musl in locking mode before it publishes the very first runnable worker.
extern "C" thread_id __wrap_spawn_thread(const char *name,void *entry,int priority,
                                         int stack_size,void *argument) {
    static std::atomic<bool> ready{false};
    if (!ready.load(std::memory_order_acquire)) {
        if (caribe_heap_init()) return -1;
        ready.store(true,std::memory_order_release);
        printf("[gui-heap] pid=%d musl locks enabled before first worker\n",int(getpid()));
        fflush(stdout);
    }
    return __real_spawn_thread(name,entry,priority,stack_size,argument);
}
