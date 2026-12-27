// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <util/message.h>
#include <util/messenger.h>

// A view sends requests to its Application. The controller supplies the
// local Messenger for the view; the request never names a destination port.
namespace os_priv {
class DirKeeper {
public:
    enum { Read=0x43424452, Presented=0x43424450, Changed=0x43424443,
           PageSize=12, MaxEntries=128 };
    static bool Dispatch(os::Message *request, const os::Messenger &target,const char *app="FileBrowser");
};
}
