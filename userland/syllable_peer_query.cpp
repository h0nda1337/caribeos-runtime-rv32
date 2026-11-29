// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_peer.h"
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <appserver/protocol.h>
#include <gui/view.h>
#include <util/message.h>
#include <util/messenger.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <unistd.h>

namespace {
constexpr int timeout = 2000000;
bool queue_contract(port_id foreign) {
    port_id inbox = create_port("peer_contract", 2), event = create_port("ephemeral", 1);
    uint32 code = 0, value = 1234, got = 0;
    size_t len = 0;
    CaribePeer peer{};
    if (inbox <= 0 || event <= 0 ||
        caribe_peer_send(inbox, 7, &value, sizeof(value), 0, foreign, 0) != -1 || errno != EPERM ||
        caribe_peer_send(inbox, 8, &value, sizeof(value), 0, event, 0) || delete_port(event)) return false;
    port_id recycled = create_port("replacement", 1);
    if (recycled <= 0 || recycled == event ||
        caribe_peer_receive(inbox, &code, &got, 1, 0, &len, &peer) != -1 || errno != EMSGSIZE ||
        caribe_peer_receive(inbox, &code, &got, sizeof(got), 0, &len, &peer) || code != 8 ||
        got != value || len != sizeof(got) || peer.pid != getpid() || peer.events || peer.reply) return false;
    if (send_msg(inbox, 9, nullptr, 0) ||
        caribe_peer_receive(inbox, &code, &got, sizeof(got), 0, &len, &peer) || code != 9 ||
        len || peer.pid != getpid() || peer.events || peer.reply) return false;
    return !delete_port(recycled) && !delete_port(inbox);
}
int registration(os::Messenger &server, proc_id pid, port_id events, os::Message &reply) {
    os::Message req(os::DR_CREATE_APP);
    return req.AddInt32("process_id", pid) || req.AddInt32("event_port", events) ||
           req.AddString("app_name", "application/caribe-peer") ||
           server.SendMessage(&req, &reply, timeout, timeout);
}
bool refused(os::Messenger &server, proc_id pid, port_id events, int expected) {
    os::Message reply;
    int32 port, error;
    return !registration(server, pid, events, reply) && !reply.FindInt32("app_cmd_port", &port) &&
           port == -1 && !reply.FindInt32("error", &error) && error == expected;
}
int run(bool abandon) {
    port_id id = get_app_server_port();
    port_info owner{};
    if (id <= 0 || get_port_info(id, &owner) || owner.pi_owner == getpid() ||
        strcmp(owner.pi_name, "gui_server_cmd")) return 1;
    if (!queue_contract(id)) return 2;
    os::Messenger server(id);
    os::Message settings(os::DR_GET_MOUSE_CFG), config;
    float speed;
    if (server.SendMessage(&settings, &config, timeout, timeout) || config.FindFloat("speed", &speed) || speed != 1.5f) return 3;
    port_id events = create_port("app_events", 2);
    if (events <= 0 || !refused(server, owner.pi_owner, events, EPERM)) return 4;
    os::Message response;
    int32 channel;
    float shine, shadow;
    if (registration(server, getpid(), events, response) || response.FindInt32("app_cmd_port", &channel) ||
        channel <= 0 || response.FindFloat("cfg_shine_tint", &shine) || response.FindFloat("cfg_shadow_tint", &shadow) ||
        shine != 0.9f || shadow != 0.9f) return 5;
    for (int i = 0; i < os::COL_COUNT; ++i) {
        os::Color32_s color;
        if (response.FindColor32("cfg_colors", &color, i)) return 6;
    }
    if (!refused(server, getpid(), events, EEXIST)) return 7;
    port_id reply = caribe_peer_reply_port(channel);
    os::AR_GetQualifiers_s req(reply);
    os::AR_GetQualifiersReply_s result;
    uint32 code;
    size_t size;
    CaribePeer peer{};
    if (reply <= 0 || caribe_peer_send(channel, os::AR_GET_QUALIFIERS, &req, sizeof(req), timeout, 0, reply) ||
        caribe_peer_receive(reply, &code, &result, sizeof(result), timeout, &size, &peer) ||
        peer.pid != owner.pi_owner || code || size != sizeof(result) || result.m_nQualifiers || delete_port(reply)) return 8;
    if (!abandon) {
        if (send_msg_x(channel, M_QUIT, nullptr, 0, timeout)) return 9;
        bool reaped = false;
        for (int i = 0; i < 200; ++i) {
            port_info info;
            if (get_port_info(channel, &info) < 0 && errno == ENOENT) { reaped = true; break; }
            usleep(10000);
        }
        if (!reaped || delete_port(events)) return 10;
    }
    printf("[syllable-peer] client=%d server=%d channel=%d qualifiers=0 close=%s PASS\n",
           int(getpid()), int(owner.pi_owner), int(channel), abandon ? "abandon" : "quit");
    fflush(stdout);
    return 0;
}
}
int main(int argc, char **argv) {
    int status = run(argc == 2 && !strcmp(argv[1], "abandon"));
    if (status) printf("[syllable-peer] failed step=%d errno=%d\n", status, errno);
    return status;
}
