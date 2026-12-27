// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/filesystem.h>
#include <cerrno>
#include <climits>
#include <cstdio>
#include <sys/stat.h>
#include <unistd.h>

extern "C" status_t get_directory_path(int fd,char *out,int capacity) {
    if(!out || capacity<1) { errno=EINVAL; return -1; }
    struct stat st{};
    if(fstat(fd,&st)) return -1;
    if(!S_ISDIR(st.st_mode)) { errno=ENOTDIR; return -1; }
    char path[40];
    snprintf(path,sizeof(path),"/proc/self/fd/%d",fd);
    ssize_t n=readlink(path,out,capacity);
    if(n<0) return -1;
    if(n==capacity) { errno=ENAMETOOLONG; return -1; }
    if(!n || out[0]!='/') { errno=ENOENT; return -1; }
    out[n]=0;
    return n;
}

extern "C" int freadlink(int fd,char *out,size_t size) {
    if(!out || !size || size>INT_MAX) { errno=EINVAL; return -1; }
    struct stat st{};
    if(fstat(fd,&st)) return -1;
    if(!S_ISLNK(st.st_mode)) { errno=EINVAL; return -1; }
    // Do not re-open the target by name if fd-relative readlink is unavailable.
    return readlinkat(fd,"",out,size);
}
