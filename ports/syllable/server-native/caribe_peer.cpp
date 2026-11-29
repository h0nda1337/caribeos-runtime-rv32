// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_peer.h"
#include <uapi/caribe_ipc.h>
#include <uapi/caribe_thread.h>
#include <cerrno>
#include <cstring>

namespace {
int call(caribe_ipc_request &r) {
    register uintptr_t a0 asm("a0") = uintptr_t(&r);
    register uintptr_t a7 asm("a7") = CARIBE_THREAD_IPC_ECALL;
    asm volatile("ecall" : "+r"(a0) : "r"(a7) : "a1", "memory");
    if (int32_t(a0) < 0) { errno = -int32_t(a0); return -1; }
    return 0;
}
caribe_ipc_request request(unsigned op, port_id port) {
    caribe_ipc_request r{};
    r.abi = CARIBE_IPC_ABI; r.operation = op; r.id = port;
    return r;
}
}
int caribe_peer_send(port_id dst, uint32 code, const void *buf, int len,
                     bigtime_t timeout, port_id events, port_id reply) {
    if (len < 0 || timeout < -1 || events < 0 || reply < 0) { errno = EINVAL; return -1; }
    auto r = request(CARIBE_IPC_SEND_ENDPOINTS, dst);
    r.code = code; r.buffer = uintptr_t(buf); r.size = len;
    r.ports = events; r.messages = reply;
    // A GUI request must not stall the controller on a full peer queue.
    r.timeout_low = timeout < 0 || timeout > 2000000 ? 2000000 : uint32_t(timeout);
    r.flags = r.timeout_low ? CARIBE_IPC_WAIT : 0;
    return call(r);
}
int caribe_peer_receive(port_id src, uint32 *code, void *buf, size_t capacity,
                        unsigned timeout_us, size_t *size, CaribePeer *peer) {
    auto r = request(CARIBE_IPC_RECEIVE_PEER, src);
    r.size = capacity; r.buffer = uintptr_t(buf); r.timeout_low = timeout_us;
    r.flags = timeout_us ? CARIBE_IPC_WAIT : 0;
    if (call(r)) return -1;
    *code = r.code; *size = r.size; *peer = {proc_id(r.owner), port_id(r.ports), port_id(r.messages)};
    return 0;
}
port_id caribe_peer_channel(port_id listener, proc_id owner, port_id events) {
    auto r = request(CARIBE_IPC_CREATE_CHANNEL, listener);
    r.limit = 15; r.owner = owner; r.ports = events;
    memcpy(r.name, "srvapp", sizeof("srvapp"));
    return call(r) ? -1 : port_id(r.id);
}
bool caribe_peer_reply_matches(const void *wire, size_t size, const CaribePeer &peer) {
    // Original Message::Flatten: size, code, target, reply token, reply port,
    // reply process, flags. Check the route before using Message::SendReply.
    int32_t header[7];
    if (!peer.pid || peer.reply <= 0 || size < sizeof(header)) return false;
    memcpy(header, wire, sizeof(header));
    return header[0] == int32_t(size) && header[4] == peer.reply && header[5] == peer.pid;
}
port_id caribe_peer_reply_port(port_id destination) {
    auto r = request(CARIBE_IPC_CREATE_REPLY, destination);
    r.limit = 2;
    memcpy(r.name, "gui_reply", sizeof("gui_reply"));
    return call(r) ? -1 : port_id(r.id);
}
port_id caribe_window_event_port(port_id server) {
    auto r = request(CARIBE_IPC_CREATE_REPLY, server);
    r.limit = 15;
    memcpy(r.name, "window_events", sizeof("window_events"));
    return call(r) ? -1 : port_id(r.id);
}
