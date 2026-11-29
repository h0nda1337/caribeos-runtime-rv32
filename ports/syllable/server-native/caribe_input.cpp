// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_input.h"
#include "inputnode.h"
#include <util/message.h>
#include <gui/guidefines.h>
#include <uapi/caribe_graphics.h>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <memory>
#include <sys/ioctl.h>
#include <unistd.h>
#include "caribe_key_tables.inc"

namespace {
int input_fd = -1;
caribe_gfx_mode mode{};
uint32_t sequence;
bool have_sequence;

unsigned raw_key(unsigned code) {
    if (code < sizeof(g_anRawKeyTab)) return g_anRawKeyTab[code];
    // evdev extended keys do not use the PS/2 E0 prefix.
    switch (code) {
    case 96: return g_anExtRawKeyTab[28]; // keypad enter
    case 97: return g_anExtRawKeyTab[29]; // right control
    case 98: return g_anExtRawKeyTab[53]; // keypad slash
    case 99: return g_anExtRawKeyTab[55]; // print screen
    case 100: return g_anExtRawKeyTab[56]; // right alt
    case 102: return g_anExtRawKeyTab[71]; // home
    case 103: return g_anExtRawKeyTab[72]; // up
    case 104: return g_anExtRawKeyTab[73]; // page up
    case 105: return g_anExtRawKeyTab[75]; // left
    case 106: return g_anExtRawKeyTab[77]; // right
    case 107: return g_anExtRawKeyTab[79]; // end
    case 108: return g_anExtRawKeyTab[80]; // down
    case 109: return g_anExtRawKeyTab[81]; // page down
    case 110: return g_anExtRawKeyTab[82]; // insert
    case 111: return g_anExtRawKeyTab[83]; // delete
    case 125: return g_anExtRawKeyTab[91];
    case 126: return g_anExtRawKeyTab[92];
    case 127: return g_anExtRawKeyTab[93];
    default: return 0;
    }
}

class NativeInput : public InputNode {
public:
    static void submit(const caribe_gfx_event &e) {
        using namespace os;
        std::unique_ptr<Message> msg;
        if (e.type == 1 && (e.value == 0 || e.value == 1)) {
            if (e.code >= 272 && e.code <= 274) {
                msg.reset(new Message(e.value ? M_MOUSE_DOWN : M_MOUSE_UP));
                if (msg->AddInt32("_button", e.code - 271) < 0) throw std::bad_alloc();
            } else {
                unsigned raw = raw_key(e.code);
                if (!raw) return;
                msg.reset(new Message(e.value ? M_KEY_DOWN : M_KEY_UP));
                if (msg->AddInt32("_key", e.value ? raw : raw | 0x80) < 0) throw std::bad_alloc();
            }
        } else if ((e.type == 2 || e.type == 3) && e.code <= 1) {
            bool absolute = e.type == 3;
            Point p = absolute ? GetMousePos() : Point(0, 0);
            float &axis = e.code ? p.y : p.x;
            unsigned extent = e.code ? mode.height : mode.width;
            int v = e.value < 0 ? 0 : e.value > 32767 ? 32767 : e.value;
            axis = absolute ? float(uint64_t(v) * (extent - 1) / 32767) : float(e.value);
            msg.reset(new Message(M_MOUSE_MOVED));
            if (msg->AddPoint(absolute ? "caribe_abs" : "delta_move", p) < 0) throw std::bad_alloc();
        } else return; // SYN records and device repeat are not new Syllable transitions.
        EnqueueEvent(msg.release());
    }
};
}

bool caribe_open_input() {
    if (input_fd >= 0) return true;
    int fd = open("/dev/caribe-graphics", O_RDWR | O_CLOEXEC);
    if (fd < 0) return false;
    int result = ioctl(fd, CARIBE_GFX_GET_MODE, &mode);
    if (result < 0 || mode.abi != CARIBE_GFX_ABI || mode.format != CARIBE_GFX_FORMAT_XRGB8888 ||
        !mode.width || !mode.height) {
        int err = result < 0 ? errno : ENOTSUP;
        close(fd);
        errno = err;
        return false;
    }
    input_fd = fd;
    return true;
}

void caribe_collect_input() {
    // Bound latency for command port traffic, even with a continuously moving pointer.
    for (unsigned i = 0; i < 32; ++i) {
        caribe_gfx_event e{};
        if (ioctl(input_fd, CARIBE_GFX_GET_EVENT, &e) < 0) {
            if (errno == EAGAIN || errno == EINTR) return;
            perror("AppServer: native input");
            exit(EXIT_FAILURE);
        }
        if (have_sequence && e.sequence != sequence + 1U) {
            dbprintf("AppServer: input event loss; cannot preserve key/button state\n");
            exit(EXIT_FAILURE);
        }
        sequence = e.sequence;
        have_sequence = true;
        NativeInput::submit(e);
    }
}
