// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/filesystem.h>
#include <atheos/fs_attribs.h>
#include <atheos/image.h>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

// Static RV32 applications have only the main executable (Syllable image 0).
extern "C" int get_image_id() { return 0; }
extern "C" int open_image_file(int id) {
    if (id==0) return open("/proc/self/exe",O_RDONLY|O_CLOEXEC);
    if (id!=IMGFILE_BIN_DIR) { errno=ENOENT; return -1; }
    char path[256];
    ssize_t n=readlink("/proc/self/exe",path,sizeof(path)-1);
    if (n<0) return -1;
    if (!n || n==sizeof(path)-1) { errno=ENAMETOOLONG; return -1; }
    path[n]=0;
    char *last=strrchr(path,'/');
    if (!last) { errno=ENOENT; return -1; }
    last[last==path ? 1:0]=0;
    return open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
}
extern "C" ssize_t read_pos(int fd,off_t pos,void *data,size_t n) { return pread(fd,data,n,pos); }
extern "C" ssize_t write_pos(int fd,off_t pos,const void *data,size_t n) { return pwrite(fd,data,n,pos); }
extern "C" int based_open(int base,const char *path,int flags,...) {
    if ((flags & (O_CREAT|O_TRUNC|O_ACCMODE))!=O_RDONLY) { errno=EROFS; return -1; }
    if (path[0]!='/' && base!=AT_FDCWD) {
        struct stat st;
        if (fstat(base,&st)) return -1;
        if (!S_ISDIR(st.st_mode)) { errno=ENOTDIR; return -1; }
    }
    return openat(base,path,flags);
}

// The newc-backed mount has no Syllable typed-attribute API. Do not invent records.
extern "C" DIR *open_attrdir(int) { errno=ENOTSUP; return nullptr; }
extern "C" struct dirent *read_attrdir(DIR *) { errno=ENOTSUP; return nullptr; }
extern "C" void rewind_attrdir(DIR *) { errno=ENOTSUP; }
extern "C" int close_attrdir(DIR *) { errno=ENOTSUP; return -1; }
extern "C" int stat_attr(int,const char *,struct attr_info *) { errno=ENOTSUP; return -1; }
extern "C" int remove_attr(int,const char *) { errno=EROFS; return -1; }
extern "C" ssize_t read_attr(int,const char *,int,void *,off_t,size_t) { errno=ENOTSUP; return -1; }
extern "C" ssize_t write_attr(int,const char *,int,int,const void *,off_t,size_t) { errno=EROFS; return -1; }
