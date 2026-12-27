// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <atheos/time.h>
#include <util/message.h>
#include <util/messenger.h>
#include "caribe_session.h"

namespace caribe_logout {
constexpr bigtime_t ResponseLimit=5000000;
constexpr bigtime_t ReadOnlyLimit=ResponseLimit+2000000;
enum : uint32 { Ask=0x434c4153, Inspect=0x434c494e, Decide=0x434c4443,
                Stay=0x434c5354, Leave=0x434c4c56, Thaw=0x434c5448 };

// XNU supplies the sender PID. A response is valid once, only from the
// current editor and only before the review expires. No response is a veto.
class Review {
    pid_t editor_=0;
    int32 ticket_=0;
    bigtime_t deadline_=0;
public:
    enum Decision { Ignore, Cancel, Approve };
    bool active() const { return editor_>0; }
    void expire(pid_t current) {
        if(active() && (current!=editor_ || get_system_time()>=deadline_)) {
            caribe_session::record("[session] logout review expired editor=%d ticket=%d\n",
                                   int(editor_),ticket_);
            editor_=0;
        }
    }
    void begin(pid_t editor,port_id events) {
        if(active() || editor<=0) return;
        ticket_=ticket_==INT_MAX ? 1 : ticket_+1;
        const bigtime_t start=get_system_time();
        os::Message msg(Ask);
        if(start<0 || events<=0 || msg.AddInt32("ticket",ticket_) ||
           os::Messenger(events).SendMessage(&msg,static_cast<os::Handler*>(nullptr),200000)) {
            caribe_session::record("[session] logout deferred; editor not ready\n");
            return;
        }
        editor_=editor;
        deadline_=start+ResponseLimit;
        caribe_session::record("[session] logout review editor=%d ticket=%d\n",int(editor_),ticket_);
    }
    Decision accept(pid_t sender,uint32 code,const void *bytes,size_t size) {
        const bigtime_t now=get_system_time();
        if(!active() || sender!=editor_ || (code!=Stay && code!=Leave) ||
           size!=sizeof(ticket_) || memcmp(bytes,&ticket_,size) || now<0 || now>=deadline_) return Ignore;
        caribe_session::record("[session] logout %s editor=%d ticket=%d\n",
                               code==Stay ? "cancelled" : "approved",int(editor_),ticket_);
        editor_=0;
        return code==Leave ? Approve : Cancel;
    }
};
}
