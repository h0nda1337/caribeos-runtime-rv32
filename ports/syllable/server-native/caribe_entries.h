// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_session.h"
#include "caribe_workfile.h"
#include <atomic>
#include <util/application.h>
#include <util/messenger.h>

namespace caribe_entries {
enum : uint32 {
    Rename=0x4345524e, Delete=0x4345444c, Accept=0x43454143,
    Cancel=0x4345434e, Execute=0x43455845, Finished=0x4345464e
};

// Single producer (window) and consumer (Application). Never accept paths,
// pointers or descriptors from a message. Only the controller does file I/O.
enum State : unsigned { Idle, Queued, Running, Done };
inline std::atomic<unsigned> state{Idle};
inline struct Job {
    caribe_work_move request;
    bool remove;
    int error;
} job{};

inline int schedule(const caribe_work_publish &original,const char *target) {
    if(state.load()!=Idle) return EBUSY;
    if(target && strnlen(target,caribe_work::capacity)==caribe_work::capacity) return ENAMETOOLONG;
    if(target && (!caribe_work::name_ok(target) || !strcmp(target,original.name))) return EINVAL;
    job={};
    job.request.source=original;
    job.remove=!target;
    if(target) memcpy(job.request.destination,target,strlen(target)+1);
    state.store(Queued,std::memory_order_release);
    if(os::Application::GetInstance()->PostMessage(Execute)) {
        unsigned queued=Queued;
        if(state.compare_exchange_strong(queued,Idle)) return EIO;
    }
    return 0;
}

inline bool dispatch(os::Message *message,const os::Messenger &window) {
    if(message->GetCode()!=Execute) return false;
    unsigned queued=Queued;
    if(!state.compare_exchange_strong(queued,Running)) return true;
    int fd=open(caribe_work::root,O_DIRECTORY|O_CLOEXEC|O_RDONLY);
    const auto &source=job.request.source;
    if(fd<0) job.error=errno;
    else {
        int status=job.remove ? ioctl(fd,CARIBE_WORK_REMOVE,&job.request.source)
                              : ioctl(fd,CARIBE_WORK_MOVE,&job.request);
        if(status) job.error=errno;
        close(fd);
    }
    caribe_session::record("[FileBrowser] %s source=%s target=%s error=%d\n",
                           job.remove ? "remove" : "move",source.name,
                           job.remove ? "-" : job.request.destination,job.error);
    os::Message done(Finished);
    state.store(Done,std::memory_order_release);
    if(window.SendMessage(&done,static_cast<os::Handler*>(nullptr),200000))
        caribe_session::record("[FileBrowser] operation delivery failed\n");
    return true;
}
}
