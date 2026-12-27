// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_font_wire.h"
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace caribe_document {
constexpr size_t limit=4096;
using Buffer=char[limit+1];

inline bool path_ok(const char *path,size_t length) {
    if(!path || length<3 || length>256 || *path!='/' || path[length-1] || memchr(path,0,length-1))
        return false;
    for(const char *part=path+1;*part;) {
        const auto n=strcspn(part,"/");
        if(n==0 || (n==1 && part[0]=='.') || (n==2 && !memcmp(part,"..",2))) return false;
        for(size_t i=0;i<n;++i)
            if(static_cast<unsigned char>(part[i])<32 || part[i]==127) return false;
        if(part==path+1 && ((n==3 && (!memcmp(part,"dev",3) || !memcmp(part,"sys",3))) ||
                             (n==4 && !memcmp(part,"proc",4)))) return false;
        part+=n;
        if(*part && !*++part) return false;
    }
    return caribe_width::utf8(reinterpret_cast<const uint8_t*>(path),length-1);
}

// Reject binary data before any bytes reach TextView or the shared clipboard.
inline bool valid(const char *data,size_t bytes) {
    if(!data || bytes>limit) return false;
    for(size_t i=0;i<bytes;++i) {
        auto c=static_cast<unsigned char>(data[i]);
        if((c<32 && c!='\n' && c!='\t' && !(c=='\r' && i+1<bytes && data[i+1]=='\n')) ||
           c==127 || (c==0xc2 && i+1<bytes && static_cast<unsigned char>(data[i+1])<0xa0))
            return false;
    }
    return caribe_width::utf8(reinterpret_cast<const uint8_t*>(data),bytes);
}

// Called in the single-threaded supervisor and again in the editor controller.
// No descriptor crosses exec or reaches a window thread. A volatile document
// must not change while its data and version are being captured.
inline int load(const char *path,size_t length,Buffer &document,struct stat *snapshot=nullptr) {
    struct stat info{};
    if(!path_ok(path,length) || lstat(path,&info) || !S_ISREG(info.st_mode) ||
       info.st_size<0 || info.st_size>off_t(limit)) return -1;
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(fd<0) return -1;
    if(fstat(fd,&info) || !S_ISREG(info.st_mode) || info.st_size<0 || info.st_size>off_t(limit)) {
        close(fd);
        return -1;
    }
    size_t bytes=0;
    while(bytes<size_t(info.st_size)) {
        ssize_t n=read(fd,document+bytes,size_t(info.st_size)-bytes);
        if(n<0 && errno==EINTR) continue;
        if(n<=0) { close(fd); return -1; }
        bytes+=size_t(n);
    }
    struct stat after{};
    bool stable=!fstat(fd,&after) && after.st_ino==info.st_ino && after.st_dev==info.st_dev &&
                after.st_size==info.st_size && after.st_mtim.tv_sec==info.st_mtim.tv_sec &&
                after.st_mtim.tv_nsec==info.st_mtim.tv_nsec;
    if(close(fd) || !stable || !valid(document,bytes)) return -1;
    if(snapshot) *snapshot=info;
    size_t used=0;
    for(size_t i=0;i<bytes;++i)
        if(document[i]!='\r') document[used++]=document[i];
    document[used]=0;
    return int(used);
}
}
