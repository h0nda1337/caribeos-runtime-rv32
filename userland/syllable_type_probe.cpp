// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_peer.h"
#include <appserver/protocol.h>
#include <atheos/msgport.h>
#include <gui/font.h>
#include <gui/view.h>
#include <util/application.h>
#include <util/message.h>
#include <util/messenger.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <unistd.h>

namespace {
bool gone(port_id channel, int token) {
    os::Message req(os::AR_DELETE_FONT), reply;
    int32 error;
    return !req.AddInt32("handle", token) &&
           !os::Messenger(channel).SendMessage(&req, &reply, 2000000, 2000000) &&
           !reply.FindInt32("error", &error) && error == -ENOENT;
}
bool rejects_short_batch(port_id channel, int server, int token) {
    port_id reply = caribe_peer_reply_port(channel);
    if (reply <= 0) return false;
    // Declares two strings, carries only the first (empty) one.
    int32 packet[] = {reply, token, 2, 0}, error = 0;
    uint32 code; size_t size; CaribePeer peer;
    bool ok = !caribe_peer_send(channel, os::AR_GET_STRING_WIDTHS, packet, sizeof(packet), 2000000, 0, reply) &&
              !caribe_peer_receive(reply, &code, &error, sizeof(error), 2000000, &size, &peer) &&
              code == 0 && size == sizeof(error) && peer.pid == server && error == -EINVAL;
    delete_port(reply);
    return ok;
}
int run() {
    os::Application app("application/caribe-view-font");
    port_info server{};
    if (get_port_info(app.GetServerPort(), &server) || server.pi_owner == getpid()) return 1;
    const auto channel = app.GetAppPort();
    int id, narrow, wide, twice, accent, mono, asc, larger;
    {
        os::View view(os::Rect(0,0,127,63), "native-font-view");
        os::Font *font = view.GetFont();
        if (!font || (id=font->GetFontID()) <= 0 || font->GetSize() != 10 ||
            font->GetFamily() != "Bitstream Vera Sans" || font->GetStyle() != "Roman") return 2;
        os::font_height h{};
        font->GetHeight(&h);
        asc = int(h.ascender);
        if (asc <= 0 || !rejects_short_batch(channel, server.pi_owner, id)) return 3;
        const char *strings[] = {"i","W","Wi","",u8"\u00e9","WiWi"};
        const int lengths[] = {1,1,2,0,2,4};
        float widths[6]{};
        font->GetStringWidths(strings, lengths, 6, widths);
        narrow = int(widths[0]); wide = int(widths[1]); accent = int(widths[4]);
        if (narrow <= 0 || wide <= narrow || accent <= 0 || widths[2] != narrow+wide ||
            widths[3] != 0 || widths[5] != 2*widths[2]) return 4;
        if (font->SetProperties(20.0f)) return 5;
        twice = int(font->GetStringWidth("W"));
        font->GetHeight(&h);
        larger = int(h.ascender);
        if (twice <= wide || larger <= asc) return 6;
        try {
            (new os::Font("Missing/ConfiguredFont"))->Release();
            return 7;
        } catch (const std::runtime_error &) {}
        auto fixed = new os::Font(DEFAULT_FONT_FIXED);
        const int fixed_id = fixed->GetFontID();
        mono = int(fixed->GetStringWidth("W"));
        bool fixed_ok = fixed->GetFamily() == "Bitstream Vera Sans Mono" &&
                        mono > 0 && fixed->GetStringWidth("i") == mono;
        fixed->Release();
        if (!fixed_ok || fixed_id != id+2 || !gone(channel, fixed_id-1) || !gone(channel, fixed_id)) return 8;
    }
    if (!gone(channel,id)) return 9;
    printf("[syllable-type] client=%d server=%d i=%d W=%d W20=%d accent=%d mono=%d asc=%d asc20=%d rollback=1 stale=1 malformed=1 PASS\n",
           int(getpid()), int(server.pi_owner), narrow, wide, twice, accent, mono, asc, larger);
    return 0;
}
}
int main() try { return run(); }
catch (const std::exception &e) { fprintf(stderr, "[syllable-type] %s\n", e.what()); return 10; }
