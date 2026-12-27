// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_workfile.h"
#include <gui/textview.h>
#include <gui/window.h>

namespace caribe_work {
class NameField final : public os::TextView {
    uint32 accept_,cancel_;
public:
    NameField(uint32 accept,uint32 cancel)
        :TextView(os::Rect(0,0,120,22),"work_name",""),accept_(accept),cancel_(cancel) {
        // Keep one extra character so an overlong paste cannot silently
        // become a different, valid file name at the 63-byte boundary.
        SetMaxLength(caribe_work::capacity);
        SetMaxUndoSize(256);
    }
    void KeyDown(const char *text,const char *raw,uint32 quals) override {
        if(*text==os::VK_ENTER || *text==os::VK_ESCAPE) {
            if(!(quals & os::QUAL_REPEAT) && (*text==os::VK_ESCAPE || !GetReadOnly()))
                GetWindow()->PostMessage(*text==os::VK_ENTER ? accept_ : cancel_,GetWindow());
            return;
        }
        if((quals & os::QUAL_CTRL) && (*raw=='a' || *raw=='A')) {
            SelectAll(false);
            Invalidate();
            Flush();
            return;
        }
        TextView::KeyDown(text,raw,quals);
    }
};
}
