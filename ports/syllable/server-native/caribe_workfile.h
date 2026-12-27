// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_document.h"
#include <sys/ioctl.h>
#include <sys/statfs.h>
#include <uapi/caribe_work.h>

namespace caribe_work {
inline constexpr char root[]="/home/guest/Desktop/Work";
inline constexpr size_t capacity=64;

inline bool available() {
    struct statfs fs{};
    return !statfs(root,&fs) && fs.f_type==0x01021994 && fs.f_namelen==capacity-1;
}

inline bool name_ok(const char *name) {
    const size_t n=strnlen(name,capacity);
    if(!n || n==capacity || name[0]=='.' || name[0]==' ' || name[n-1]==' ') return false;
    for(size_t i=0;i<n;++i)
        if(name[i]=='/' || name[i]=='\\' || static_cast<unsigned char>(name[i])<=31) return false;
    return caribe_document::valid(name,n);
}

inline const char *leaf(const char *path) {
    if(!path || strncmp(root,path,sizeof(root)-1) || path[sizeof(root)-1]!='/') return nullptr;
    const char *name=path+sizeof(root);
    return name_ok(name) ? name : nullptr;
}

// Only the Application controller touches file descriptors or the version.
class Document {
    caribe_work_publish version_{};
    static void identify(caribe_work_publish &id,const struct stat &st) {
        id.expected_ino=uint32_t(st.st_ino);
        id.expected_mtime_ns=uint64_t(st.st_mtim.tv_sec)*1000000000U+st.st_mtim.tv_nsec;
    }
public:
    void opened(const char *path,const struct stat &st) {
        if(auto name=leaf(path)) {
            identify(version_,st);
            memcpy(version_.name,name,strlen(name)+1);
        }
    }

    int publish(const char *name,const char *data,size_t bytes,bool replace) {
        if(!name_ok(name) || !caribe_document::valid(data,bytes)) return EINVAL;
        caribe_work_publish req{};
        if(replace) {
            if(!version_.expected_ino || strcmp(version_.name,name)) return ESTALE;
            req=version_;
        } else memcpy(req.name,name,strlen(name)+1);
        req.abi=CARIBE_WORK_ABI;
        int fd=open(root,O_TMPFILE|O_WRONLY|O_CLOEXEC,0600);
        if(fd<0) return errno;
        int error=0;
        size_t offset=0;
        while(offset<bytes) {
            ssize_t n=write(fd,data+offset,bytes-offset);
            if(n<0 && errno==EINTR) continue;
            if(n<=0) { error=n<0 ? errno : EIO; break; }
            offset+=size_t(n);
        }
        struct stat next{};
        if(!error && (fsync(fd) || fstat(fd,&next))) error=errno;
        if(!error && (next.st_nlink || next.st_size!=off_t(bytes))) error=EIO;
        if(!error && ioctl(fd,CARIBE_WORK_PUBLISH,&req)) error=errno;
        // Publish is the commit point. An unpublished temp dies on last close.
        close(fd);
        if(!error) {
            version_=req;
            identify(version_,next);
        }
        return error;
    }
};
}
