// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/msgport.h>
#include <appserver/protocol.h>
#include <util/message.h>
#include <util/messenger.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <unistd.h>

int main() {
    port_id id = get_app_server_port();
    port_info owner{};
    if (id < 0 || get_port_info(id, &owner) < 0 || owner.pi_owner == getpid() ||
        strcmp(owner.pi_name, "gui_server_cmd")) return 1;
    os::Messenger server(id);
    os::Message req(os::DR_GET_MOUSE_CFG), reply;
    if (server.SendMessage(&req, &reply, 2000000, 2000000) < 0) return 2;
    float speed, accel;
    int32 delay;
    bool swap;
    if (reply.FindFloat("speed", &speed) || reply.FindFloat("acceleration", &accel) ||
        reply.FindInt32("doubleclick", &delay) || reply.FindBool("swapbuttons", &swap) ||
        speed != 1.5f || accel != 0.0f || delay != 500000 || swap) return 3;
    os::Message registration(os::DR_CREATE_APP), refused;
    port_id events = create_port("query_events", 2);
    if (events < 0) return 4;
    int32 app_port, error;
    if (registration.AddInt32("process_id", getpid()) || registration.AddInt32("event_port", events) ||
        registration.AddString("app_name", "application/caribe-query") ||
        server.SendMessage(&registration, &refused, 2000000, 2000000) < 0 ||
        refused.FindInt32("app_cmd_port", &app_port) || app_port != -1 ||
        refused.FindInt32("error", &error) || error != ENOTSUP || delete_port(events) < 0) return 5;
    printf("[syllable-session] client=%d server=%d typed settings and registration rejection PASS\n",
           int(getpid()), int(owner.pi_owner));
    return 0;
}
