// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_editor.h"
#include <gui/button.h>
#include <gui/stringview.h>
#include <gui/textview.h>
#include <gui/window.h>

namespace caribe_editor {
class NameField final : public os::TextView {
public:
    NameField():TextView(os::Rect(0,0,120,22),"work_name","") {
        // Keep one extra character so an overlong paste cannot silently
        // become a different, valid file name at the 63-byte boundary.
        SetMaxLength(caribe_work::capacity);
        SetMaxUndoSize(256);
    }
    void KeyDown(const char *text,const char *raw,uint32 quals) override {
        if(*text==os::VK_ENTER || *text==os::VK_ESCAPE) {
            if(!(quals & os::QUAL_REPEAT))
                GetWindow()->PostMessage(*text==os::VK_ENTER ? Accept : Cancel,GetWindow());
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

// All controls are real Syllable child views sharing the existing window and
// looper. No nested modal loop, extra top-level worker or filesystem handle.
class SaveBar final : public os::View {
    NameField *field_;
    os::Button *save_,*cancel_,*discard_;
    bool closing_=false;
    void layout() {
        const float right=GetBounds().right;
        field_->SetFrame(os::Rect(90,4,right-(closing_ ? 230 : 151),26));
        discard_->SetFrame(os::Rect(right-224,3,right-150,27));
        save_->SetFrame(os::Rect(right-145,3,right-78,27));
        cancel_->SetFrame(os::Rect(right-73,3,right-5,27));
    }
public:
    explicit SaveBar(os::Window *target)
        :View(os::Rect(0,0,511,30),"work_save") {
        AddChild(new os::StringView(os::Rect(6,4,88,26),"work_label","Work (RAM)"));
        AddChild(field_=new NameField);
        auto button=[&](const char *label,uint32 code) {
            auto *b=new os::Button(os::Rect(0,0,64,24),label,label,new os::Message(code));
            b->SetTarget(target);
            AddChild(b);
            return b;
        };
        save_=button("Save",Accept);
        cancel_=button("Cancel",Cancel);
        discard_=button("Discard",Discard);
        discard_->Hide();
        layout();
    }
    void FrameSized(const os::Point &) override { layout(); }
    void begin(const char *suggestion,bool closing) {
        if(closing_!=closing) {
            closing_=closing;
            discard_->Show(closing);
            layout();
        }
        field_->Set(suggestion,false);
        field_->MakeFocus();
        field_->SelectAll(false);
        field_->Invalidate();
        Flush();
    }
    const char *name() const {
        const auto &lines=field_->GetBuffer();
        return lines.size()==1 ? lines[0].c_str() : "";
    }
};
}
