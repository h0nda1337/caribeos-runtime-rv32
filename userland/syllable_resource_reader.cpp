// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/filesystem.h>
#include <atheos/image.h>
#include <storage/file.h>
#include <util/resources.h>
#include <util/catalog.h>
#include <util/exceptions.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <unistd.h>

namespace {
struct Entry { const char *name; int size; unsigned crc; };
const Entry entries[]={
#include "resource-index.inc"
};
constexpr char self[]="/proc/self/exe", main_path[]="/bin/resource-reader", other_path[]="/bin/resource-other";
int identity(const char *expected) {
    char path[160], prefix[2]={'?', '!'};
    ssize_t n=readlink(self,path,sizeof(path));
    if (n!=(ssize_t)strlen(expected) || memcmp(expected,path,n)) return 10;
    if (readlink(self,prefix,1)!=1 || prefix[0]!='/' || prefix[1]!='!') return 11;
    struct stat link{},plain{},opened{};
    if (lstat(self,&link) || !S_ISLNK(link.st_mode) || link.st_size!=n ||
        stat(expected,&plain) || stat(self,&opened) || !S_ISREG(opened.st_mode) ||
        opened.st_size!=plain.st_size) return 12;
    if (open(self,O_RDONLY|O_NOFOLLOW)!=-1 || errno!=ELOOP ||
        open(self,O_RDONLY|O_DIRECTORY)!=-1 || errno!=ENOTDIR ||
        open(self,O_WRONLY)!=-1 || errno!=EROFS || open_image_file(42)!=-1 || errno!=ENOENT) return 13;
    int fd=open_image_file(get_image_id());
    if (fd<0 || fstat(fd,&opened) || opened.st_size!=plain.st_size || !(fcntl(fd,F_GETFD)&FD_CLOEXEC)) return 14;
    char magic[4];
    bool elf=pread(fd,magic,4,0)==4 && !memcmp(magic,"\177ELF",4);
    close(fd);
    int dir=open_image_file(IMGFILE_BIN_DIR);
    if (dir<0) return 15;
    fd=based_open(dir,strrchr(expected,'/')+1,O_RDONLY);
    close(dir);
    if (fd<0) return 16;
    bool matched=!fstat(fd,&opened) && opened.st_size==plain.st_size;
    close(fd);
    return matched && elf ? 0 : 17;
}
int resources() {
    os::File image(open_image_file(get_image_id()));
    char attr;
    if (image.ReadAttr("os::MimeType",0,&attr,0,1)!=-1 || errno!=ENOTSUP ||
        image.WriteAttr("os::MimeType",0,0,&attr,0,1)!=-1 || errno!=EROFS) return 26;
    os::Resources archive(&image);
    archive.DetachStream();
    if (archive.GetResourceCount()!=(int)(sizeof(entries)/sizeof(entries[0]))) return 20;
    for (auto &e:entries) {
        std::unique_ptr<os::ResStream> stream(archive.GetResourceStream(e.name));
        if (!stream || stream->GetSize()!=e.size) return 21;
        unsigned crc=~0u;
        unsigned char buf[256]; int total=0; ssize_t n;
        while ((n=stream->Read(buf,sizeof(buf)))>0) {
            for (int i=0;i<n;++i) {
                crc^=buf[i];
                for (int bit=0;bit<8;++bit) crc=(crc>>1)^(0xedb88320u & (0u-(crc&1u)));
            }
            total+=n;
        }
        if (n!=0 || total!=e.size || ~crc!=e.crc) return 22;
    }
    for (int es=0;es<2;++es) {
        std::unique_ptr<os::ResStream> s(archive.GetResourceStream(es?"es/FileBrowser.catalog":"FileBrowser.catalog"));
        os::Catalog cat;
        if (!s || cat.Load(s.get()) || cat.GetString(0)!=(es?"Navegador de archivos":"FileBrowser") ||
            cat.GetString(101)!=(es?u8"\u00cdconos":"Icons")) return 23;
    }
    if (archive.GetResourceStream("missing.png")) return 24;
    // More than the guest fd limit: image-owned streams must be released.
    for (int i=0;i<32;++i) {
        os::Resources owned(0);
        if (owned.GetResourceCount()!=archive.GetResourceCount()) return 25;
    }
    return 0;
}
}
int main(int argc,char **argv) try {
    bool other=argc==2 && !strcmp(argv[1],"--other");
    int rc=identity(other?other_path:main_path);
    if (rc) { fprintf(stderr,"identity check %d (errno %d)\n",rc,errno); return rc; }
    if (other) {
        os::File f(open_image_file(0));
        try { os::Resources unexpected(&f); return 30; }
        catch (const os::errno_exception &e) { if (e.error()!=ENOENT) return 31; }
        puts("[syllable-resource] exec: distinct image, spoofed argv ignored, no resource section PASS");
        return 0;
    }
    if ((rc=resources())!=0) return rc;
    puts("[syllable-resource] original File/Resources/Catalog: 8 PNG, 10 catalogs, English and Spanish PASS");
    fflush(stdout);
    pid_t child=fork();
    if (child==0) {
        if ((rc=identity(main_path))!=0) _exit(rc);
        execl(other_path,"/not/the/image","--other",(char*)nullptr); _exit(32);
    }
    int status=0;
    if (child<0 || waitpid(child,&status,0)!=child || !WIFEXITED(status) || WEXITSTATUS(status)) {
        fprintf(stderr,"resource child status=%d errno=%d\n",status,errno); return 33;
    }
    if (identity(main_path)) return 34;
    puts("[syllable-resource] inherited image before exec, parent image unchanged after wait PASS");
    return 0;
} catch (...) { fprintf(stderr,"resource exception errno=%d\n",errno); return 35; }
