// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_entries.h"
#include "caribe_name_field.h"
#include <gui/button.h>
#include <gui/icondirview.h>
#include <gui/stringview.h>
#include <gui/window.h>

namespace caribe_entries {
class EntryBar final : public os::View {
    os::StringView *status_;
    caribe_work::NameField *field_;
    os::Button *apply_,*cancel_;
    caribe_work_publish original_{};
    bool remove_=false,stale_=false,active_=false;
    void layout() {
        float right=GetBounds().right;
        status_->SetFrame(os::Rect(8,2,right-8,21));
        field_->SetFrame(os::Rect(7,26,right-170,49));
        apply_->SetFrame(os::Rect(right-163,25,right-84,50));
        cancel_->SetFrame(os::Rect(right-79,25,right-6,50));
    }
public:
    explicit EntryBar(os::Window *owner)
        :View(os::Rect(0,0,owner->GetBounds().right,55),"work_entry",
              os::CF_FOLLOW_LEFT|os::CF_FOLLOW_RIGHT|os::CF_FOLLOW_BOTTOM) {
        AddChild(status_=new os::StringView(os::Rect(8,2,GetBounds().right-8,21),"status",""));
        AddChild(field_=new caribe_work::NameField(Accept,Cancel));
        auto button=[&](const char *label,uint32 code) {
            auto *b=new os::Button(os::Rect(0,0,76,24),label,label,new os::Message(code));
            b->SetTarget(owner);
            AddChild(b);
            return b;
        };
        apply_=button("Rename",Accept);
        cancel_=button("Cancel",Cancel);
        layout();
    }
    void FrameSized(const os::Point &) override { layout(); }

    void begin(os::IconDirectoryView *view,const os::DirectoryIconData &entry,bool remove) {
        active_=true;
        remove_=remove;
        stale_=false;
        original_={};
        original_.abi=CARIBE_WORK_ABI;
        original_.expected_ino=entry.m_sStat.st_ino;
        original_.expected_mtime_ns=uint64_t(entry.m_sStat.st_mtim.tv_sec)*1000000000U+
                                     entry.m_sStat.st_mtim.tv_nsec;
        memcpy(original_.name,entry.m_zPath.c_str(),entry.m_zPath.size()+1);
        auto r=view->GetFrame();
        auto bar=r;
        bar.top=r.bottom-55;
        r.bottom=bar.top-1;
        view->SetFrame(r);
        if(!GetWindow()) view->GetWindow()->AddChild(this);
        else Show();
        SetFrame(bar);
        status_->SetString(remove ? "Delete this file from Work? This cannot be undone." : "Rename file in Work");
        apply_->SetLabel(remove ? "Delete" : "Rename");
        apply_->SetEnable(true);
        field_->SetReadOnly(false);
        field_->Set(original_.name,false);
        field_->SetReadOnly(remove);
        field_->MakeFocus();
        if(!remove) field_->SelectAll(false);
        field_->Invalidate();
        Flush();
    }
    bool active() const { return active_; }
    void dismiss(os::IconDirectoryView *view) {
        if(!active_) return;
        active_=false;
        view->MakeFocus();
        Hide();
        auto r=view->GetFrame();
        r.bottom=GetFrame().bottom;
        view->SetFrame(r);
        Flush();
    }
    void report(int error) {
        const char *reason;
        switch(error) {
        case ESTALE: reason="File changed. Cancel and select it again."; stale_=true; break;
        case EEXIST: reason="Name already used. Choose another name."; break;
        case ENAMETOOLONG: reason="Name exceeds 63 bytes."; break;
        case EINVAL: reason="Choose a different valid file name."; break;
        default: reason="Could not change the file."; break;
        }
        status_->SetString(reason);
        apply_->SetEnable(!stale_);
        field_->SetReadOnly(remove_ || stale_);
        field_->MakeFocus();
        if(!field_->GetReadOnly()) field_->SelectAll(false);
        field_->Invalidate();
        Flush();
    }
    void submit() {
        if(stale_ || state.load()!=Idle) return;
        const auto &lines=field_->GetBuffer();
        const char *target=lines.size()==1 ? lines[0].c_str() : "";
        int error=schedule(original_,remove_ ? nullptr : target);
        if(error) { report(error); return; }
        field_->SetReadOnly(true);
        apply_->SetEnable(false);
    }
};

class Commands {
    EntryBar *bar_=nullptr;
    void begin(os::IconDirectoryView *view,bool remove) {
        if(view->JobsPending() || view->GetPath()!=caribe_work::root) return;
        const os::DirectoryIconData *entry=nullptr;
        for(uint i=0;i<view->GetIconCount();++i) {
            if(!view->GetIconSelected(i)) continue;
            if(entry) return;
            entry=static_cast<const os::DirectoryIconData*>(view->GetIconData(i));
        }
        if(!entry || !S_ISREG(entry->m_sStat.st_mode) || !entry->m_sStat.st_ino ||
           !caribe_work::name_ok(entry->m_zPath.c_str())) return;
        if(!bar_) bar_=new EntryBar(view->GetWindow());
        bar_->begin(view,*entry,remove);
    }
public:
    bool handle(os::IconDirectoryView *view,uint32 code) {
        if(code==Rename || code==Delete) {
            if(!bar_ || !bar_->active()) begin(view,code==Delete);
        } else if(code==Finished) {
            if(state.load(std::memory_order_acquire)!=Done) return true;
            int error=job.error;
            state.store(Idle,std::memory_order_release);
            if(bar_ && bar_->active()) {
                if(!error) bar_->dismiss(view);
                else bar_->report(error);
            }
            if(error==ESTALE) view->ReRead();
        } else if(code==Accept || code==Cancel) {
            if(bar_ && bar_->active() && state.load()==Idle) {
                if(code==Cancel) bar_->dismiss(view);
                else bar_->submit();
            }
        } else return false;
        return true;
    }

    bool navigating(os::IconDirectoryView *view) {
        if(state.load()!=Idle) return false;
        if(bar_) bar_->dismiss(view);
        return true;
    }
};
}
