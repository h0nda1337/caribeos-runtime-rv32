// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_directory.h"
#include "caribe_session.h"
#include "caribe_workfile.h"
#ifdef CARIBE_SYLLABLE_ENTRIES
#include "caribe_drop.h"
#endif
#include <util/application.h>
#include <cstdio>
#include <sys/inotify.h>

namespace caribe_directory {
// Only the Application looper owns the descriptor. A notification cannot
// name a file to open or a port to contact; the view rescans its own path.
class WorkWatch {
    static constexpr uint32_t names=IN_CREATE|IN_DELETE|IN_MOVE;
#ifdef CARIBE_SYLLABLE_ENTRIES
    static constexpr uint32_t events=names|IN_MODIFY;
    char modified[caribe_work::capacity]{};
#else
    static constexpr uint32_t events=names;
#endif
    int fd=-1, wd=-1;
    int32 current=0;
    bool waiting=false;
    int records=0;
    bool overflow=false;

public:
    void detach(os::Application *app) {
        if(fd<0) return;
        app->RemoveTimer(app,Timer);
        close(fd);
        fd=wd=-1;
        caribe_session::record("[FileBrowser] watch detached generation=%d\n",current);
    }

private:
    int receive() {
        // One read can hold the entire Work queue plus its overflow record.
        alignas(inotify_event) unsigned char bytes[1536];
        const ssize_t size=read(fd,bytes,sizeof(bytes));
        if(size<0) return errno==EAGAIN || errno==EINTR ? 0 : errno;
        if(!size) return EIO;
        for(size_t pos=0;pos<size_t(size);) {
            inotify_event event{};
            if(sizeof(event)>size_t(size)-pos) return EPROTO;
            memcpy(&event,bytes+pos,sizeof(event));
            pos+=sizeof(event);
            if(event.len>size_t(size)-pos) return EPROTO;
            if(event.mask&IN_Q_OVERFLOW) overflow=true;
            else if(event.wd!=wd || !(event.mask&events)) return EPROTO;
#ifdef CARIBE_SYLLABLE_ENTRIES
            else if(event.mask==IN_MODIFY) {
                const char *name=reinterpret_cast<const char *>(bytes+pos);
                if(!event.len || !memchr(name,0,event.len)) return EPROTO;
                pos+=event.len;
                if(!caribe_work::name_ok(name)) { ++records; continue; }
                if(!modified[0] || !strcmp(name,modified)) {
                    memcpy(modified,name,strlen(name)+1);
                    continue;
                }
                // Multiple changed names in one batch require a full rescan.
                if(!records) ++records;
                continue;
            }
#endif
            pos+=event.len;
            ++records;
        }
        return 0;
    }
public:
    enum { Timer=0x43425754 };
    WorkWatch()=default;
    WorkWatch(const WorkWatch &)=delete;
    WorkWatch &operator=(const WorkWatch &)=delete;

    void observe(os::Application *app,os::Message *request) {
        using os_priv::DirKeeper;
        const uint32 code=request->GetCode();
        if(code!=DirKeeper::Read && code!=DirKeeper::Presented) return;
        int32 gen=0;
        const char *path=nullptr;
        if(request->FindInt32("generation",&gen) || gen<=0 ||
           request->FindString("path",&path) || !path) return;
        if(code==DirKeeper::Presented) {
            if(gen==current && !strcmp(path,caribe_work::root)) waiting=false;
            return;
        }
        if(strcmp(path,caribe_work::root)) { detach(app); return; }
        current=gen;
#ifdef CARIBE_SYLLABLE_ENTRIES
        modified[0]=0;
#endif
        records=0;
        overflow=false;
        waiting=true;
        // Arm before opendir. Events arriving during a scan stay queued
        // until this exact generation has finished its window layout.
        if(fd>=0 || !caribe_work::available()) return;
        fd=inotify_init1(IN_CLOEXEC|IN_NONBLOCK);
        if(fd>=0) wd=inotify_add_watch(fd,caribe_work::root,events|IN_ONLYDIR);
        if(wd<0) {
            const int error=errno;
            if(fd>=0) close(fd);
            fd=-1;
            caribe_session::record("[FileBrowser] watch unavailable error=%d\n",error);
            return;
        }
        app->AddTimer(app,Timer,125000,false);
        caribe_session::record("[FileBrowser] watch armed generation=%d\n",gen);
    }

    void tick(os::Application *app,const os::Messenger &target) {
        if(fd<0 || waiting) return;
        if(!records) {
            if(int error=receive()) {
                caribe_session::record("[FileBrowser] watch read error=%d\n",error);
                detach(app);
                return;
            }
#ifdef CARIBE_SYLLABLE_ENTRIES
            if(!records && modified[0]) {
                char path[sizeof(caribe_work::root)+sizeof(modified)];
                snprintf(path,sizeof(path),"%s/%s",caribe_work::root,modified);
                struct stat st{};
                if(!lstat(path,&st) && S_ISREG(st.st_mode)) {
                    os::Message update(caribe_drop::Refresh);
                    const int64 stamp=int64(st.st_mtim.tv_sec)*1000000000+st.st_mtim.tv_nsec;
                    if(update.AddInt32("generation",current) || update.AddString("name",modified) ||
                       update.AddInt64("ino",st.st_ino) || update.AddInt64("mtime",stamp) ||
                       update.AddInt64("size",st.st_size) ||
                       target.SendMessage(&update,static_cast<os::Handler*>(nullptr),0)) return;
                    caribe_session::record("[FileBrowser] version generation=%d inode=%lld bytes=%lld\n",
                                           current,(long long)st.st_ino,(long long)st.st_size);
                } else ++records;
                modified[0]=0;
            }
#endif
            if(!records) return;
        }
        os::Message changed(os_priv::DirKeeper::Changed);
        if(changed.AddInt32("generation",current) ||
           target.SendMessage(&changed,static_cast<os::Handler*>(nullptr),0)) return;
        waiting=true;
        caribe_session::record("[FileBrowser] watch changed generation=%d records=%d overflow=%d\n",
                               current,records,int(overflow));
    }
};
}
