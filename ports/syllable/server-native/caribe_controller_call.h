// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_peer.h"
#include <atheos/kdebug.h>
#include <atheos/semaphore.h>
#include <cerrno>
#include <cstdlib>
#include <stdexcept>

// One producer (the app worker), one consumer (the display controller).
// The worker's receive buffer is borrowed until the completion semaphore fires.
class CaribeControllerCall {
    enum : unsigned { idle, ready, closed };
    unsigned state = idle;
    sem_id completed;
public:
    struct Request { uint32 code; const void *bytes; size_t size; CaribePeer peer; };
private:
    Request packet{};
public:
    CaribeControllerCall() : completed(create_semaphore("gui_dispatch", 0, 0)) {
        if (completed < 0) throw std::runtime_error("controller semaphore");
    }
    CaribeControllerCall(const CaribeControllerCall &) = delete;
    CaribeControllerCall &operator=(const CaribeControllerCall &) = delete;
    ~CaribeControllerCall() { delete_semaphore(completed); }
    void submit(Request value) {
        packet = value;
        unsigned old = idle;
        if (!__atomic_compare_exchange_n(&state, &old, ready, false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) return;
        while (lock_semaphore(completed) < 0) if (errno != EINTR) abort();
    }
    template<class F> void drain(bool stopping, F dispatch) {
        if (stopping) {
            if (__atomic_exchange_n(&state, closed, __ATOMIC_ACQ_REL) != ready) return;
        } else {
            if (__atomic_load_n(&state, __ATOMIC_ACQUIRE) != ready) return;
            try { dispatch(packet); } catch (...) {
                // The bounded client call can time out; never strand the worker.
                dbprintf("[AppServer] controller request failed\n");
            }
            __atomic_store_n(&state, idle, __ATOMIC_RELEASE);
        }
        if (unlock_semaphore(completed) < 0) abort();
    }
};
