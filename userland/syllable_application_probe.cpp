// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/messages.h>
#include "caribe_locale.h"
#include <atheos/msgport.h>
#include <gui/guidefines.h>
#include <util/application.h>
#include <util/locale.h>
#include <util/message.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <unistd.h>

namespace {
constexpr uint32 delivered = 0x434152;
int started, dispatched, stopped;
class Client final : public os::Application {
public:
    Client() : Application("application/caribe-lifecycle") {}
    void Started() override {
        os::Message msg(delivered);
        ++started;
        if (msg.AddInt32("cookie", 195) || PostMessage(&msg, this)) _exit(11);
    }
    void HandleMessage(os::Message *msg) override {
        if (msg->GetCode() != delivered) { Application::HandleMessage(msg); return; }
        int32 cookie;
        if (msg->FindInt32("cookie", &cookie) || cookie != 195 || GetQualifiers() != os::QUAL_LSHIFT) _exit(12);
        ++dispatched;
        if (PostMessage(M_QUIT)) _exit(13);
    }
    bool OkToQuit() override { ++stopped; return true; }
};
}
int main(int argc, char **argv) {
    bool absent = argc == 2 && !strcmp(argv[1], "absent");
    if (setenv("LANG", "es_MX", 1) || setenv("HOME", "/app-test", 1) || os::Application::GetInstance()) return 1;
    os::Message prefs;
    const char *first, *second;
    if (!caribe_read_locale_preferences("/app-test", prefs) || prefs.FindString("LANG", &first) ||
        prefs.FindString("LANG", &second, 1) || strcmp(first, "es") || strcmp(second, "en") ||
        caribe_read_locale_preferences("/missing-app-home", prefs)) return 6;
    Client *client;
    try { client = new Client; }
    catch (const std::runtime_error &e) {
        if (!absent || strcmp(e.what(), "no AppServer") || os::Application::GetInstance()) return 2;
        puts("[syllable-app] absent server: construction rolled back PASS");
        return 0;
    }
    if (absent || client != os::Application::GetInstance() || client->GetAppPort() <= 0 ||
        strcmp(client->GetApplicationLocale()->GetName().c_str(), "es")) return 3;
    port_info server{};
    if (get_port_info(client->GetServerPort(), &server) || server.pi_owner == getpid()) return 4;
    const int channel = client->GetAppPort();
    // Original Application::Run owns this object and deletes it on M_QUIT.
    if (client->Run() != getpid() || os::Application::GetInstance() ||
        started != 1 || dispatched != 1 || stopped != 1) return 5;
    printf("[syllable-app] client=%d server=%d channel=%d locale=es shift=1 callbacks=1/1/1 singleton=cleared PASS\n",
           int(getpid()), int(server.pi_owner), channel);
    return 0;
}
