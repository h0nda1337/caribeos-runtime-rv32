// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_workfile.h"
#include "caribe_drop.h"
#include "caribe_logout.h"
#include <atomic>
#include <util/application.h>

namespace caribe_editor {
enum : uint32 {
    Submit=0x43575342, Completed=0x4357444e, Accept=0x43574143,
    Cancel=0x4357434c, Discard=0x43574453,
    ReadDrop=0x43524450, FinishDrop=0x43464450
};

// Internal messages only signal a transition. A drop copies and validates
// a versioned Work path before passing it to the file controller.
enum Phase : unsigned { Idle, Queued, Writing, Done, DropQueued, Reading, Loaded };
inline bool enabled=false;
inline std::atomic<unsigned> phase{Idle};
// Only the window reading the live document can approve a shutdown.
enum ReviewState : unsigned { Clear, Waiting, Inspecting, Veto, Approved };
inline std::atomic<unsigned> review{Clear};
inline struct Job {
    char name[caribe_work::capacity];
    caribe_document::Buffer data;
    size_t length;
    bool replace;
    int error;
} job{};

// The controller stages a version in the inactive slot. Only the Window
// worker can commit it, after checking for edits made while the file was read.
inline struct Drop {
    caribe_drop::File file;
    unsigned current=0;
    int error=0;
    caribe_document::Buffer text;
} drop{};

template<class Lines> bool matches(const Lines &lines) {
    size_t pos=0;
    for(size_t i=0;i<lines.size();++i) {
        if(i && (pos==job.length || job.data[pos++]!='\n')) return false;
        if(lines[i].size()>job.length-pos || memcmp(job.data+pos,lines[i].c_str(),lines[i].size())) return false;
        pos+=lines[i].size();
    }
    return pos==job.length;
}

// Single producer: AEdit's window worker. The controller owns job from
// Queued through Writing. Only the worker can consume Done and reset it.
template<class Lines> int submit(const char *name,bool replace,const Lines &lines) {
    if(!enabled || phase.load()!=Idle) return EBUSY;
    if(strnlen(name,caribe_work::capacity)==caribe_work::capacity) return ENAMETOOLONG;
    if(!caribe_work::name_ok(name)) return EINVAL;
    size_t n=0;
    for(size_t i=0;i<lines.size();++i) {
        if(i) {
            if(n==caribe_document::limit) return EFBIG;
            job.data[n++]='\n';
        }
        if(lines[i].size()>caribe_document::limit-n) return EFBIG;
        memcpy(job.data+n,lines[i].c_str(),lines[i].size());
        n+=lines[i].size();
    }
    job.data[n]=0;
    job.length=n;
    job.replace=replace;
    memcpy(job.name,name,strlen(name)+1);
    phase.store(Queued,std::memory_order_release);
    if(os::Application::GetInstance()->PostMessage(Submit)) {
        unsigned queued=Queued;
        if(phase.compare_exchange_strong(queued,Idle)) return EIO;
    }
    return 0;
}

inline const char *failure(int error) {
    switch(error) {
        case EEXIST: return "Name already used. Choose another name.";
        case ESTALE: return "File changed outside AEdit. Save a copy.";
        case EACCES: return "Read-only file. Save a copy.";
        case ENOSPC: return "Work is full. No changes saved.";
        case EFBIG: return "Document exceeds 4096 bytes.";
        case ENAMETOOLONG: return "Name exceeds 63 bytes.";
        case EINVAL: return "Invalid document or file name.";
        default: return "Save failed. Your edits are still open.";
    }
}
}
