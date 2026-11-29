// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <atheos/types.h>
#include <stddef.h>

struct CaribePeer { proc_id pid; port_id events, reply; };
int caribe_peer_send(port_id dst, uint32 code, const void *buf, int len,
                     bigtime_t timeout, port_id events, port_id reply);
int caribe_peer_receive(port_id src, uint32 *code, void *buf, size_t capacity,
                        unsigned timeout_us, size_t *size, CaribePeer *peer);
port_id caribe_peer_channel(port_id listener, proc_id owner, port_id events);
port_id caribe_peer_reply_port(port_id destination);
constexpr int CARIBE_WINDOW_EVENT_QUEUE = -2;
port_id caribe_window_event_port(port_id server);
bool caribe_peer_reply_matches(const void *wire, size_t size, const CaribePeer &peer);
