// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_workfile.h"
#include <util/message.h>
#include <util/typecodes.h>

// A file reference, never a descriptor or file contents. Retain Syllable's
// file/path convention and bind it to the version shown by FileBrowser.
namespace caribe_drop {
constexpr int code=1234;
constexpr uint32 Refresh=0x43445652;
struct File {
    char path[sizeof(caribe_work::root)+caribe_work::capacity]{};
    int64 inode=0,stamp=0;
    bool matches(const struct stat &st) const {
        return inode==int64(st.st_ino) && stamp==int64(st.st_mtim.tv_sec)*1000000000+st.st_mtim.tv_nsec;
    }
    bool encode(os::Message &msg) const {
        return !msg.AddString("file/path",path) && !msg.AddInt64("file/ino",inode) &&
               !msg.AddInt64("file/mtime",stamp);
    }
    bool decode(const os::Message &msg) {
        const void *raw=nullptr;
        size_t size=0;
        if(msg.GetCode()!=code || msg.CountNames()!=3 ||
           msg.FindData("file/path",os::T_STRING,&raw,&size) || !raw || size>sizeof(path) ||
           !caribe_document::path_ok(static_cast<const char *>(raw),size) ||
           !caribe_work::leaf(static_cast<const char *>(raw)) ||
           msg.FindInt64("file/ino",&inode) || inode<=0 || inode>UINT32_MAX ||
           msg.FindInt64("file/mtime",&stamp) || stamp<0) return false;
        for(const char *key:{"file/path","file/ino","file/mtime"}) {
            int count=0;
            if(msg.GetNameInfo(key,nullptr,&count) || count!=1) return false;
        }
        memcpy(path,raw,size);
        return true;
    }
};
}
