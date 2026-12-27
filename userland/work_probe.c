/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <include/uapi/caribe_work.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr,"[work] FAIL %d: %s errno=%d\n",__LINE__,#x,errno); exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
#define DESKTOP "/home/guest/Desktop"
#define ROOT DESKTOP "/Work"
#define LICENSE DESKTOP "/Documents/LICENSE"
#define BAD ((void *)(uintptr_t)0xffffffff)

static void expect(int fd,const char *text)
{
    char data[96]={0};
    size_t n=strlen(text);
    CHECK(n<sizeof(data) && pread(fd,data,sizeof(data),0)==(ssize_t)n && !memcmp(data,text,n));
}

static int count_names(const char *path,const char *wanted)
{
    DIR *dir=opendir(path);
    CHECK(dir);
    int found=0;
    struct dirent *de;
    errno=0;
    while ((de=readdir(dir))) {
        if (!strcmp(de->d_name,".") || !strcmp(de->d_name,"..")) continue;
        if (!wanted || !strcmp(de->d_name,wanted)) ++found;
    }
    CHECK(!errno && !closedir(dir));
    return found;
}

static void boundaries(int enabled)
{
    struct stat st;
    int fd=open(LICENSE,O_RDONLY);
    CHECK(fd>=0 && !fstat(fd,&st) && st.st_size==1275);
    ERROR(write(fd,"bad",3),EBADF);
    CHECK(!close(fd) && open(LICENSE,O_WRONLY|O_TRUNC)<0);
    ERROR(unlink(LICENSE),EROFS);
    CHECK(count_names(DESKTOP,"Work")==enabled);
    CHECK(open(DESKTOP "/Work2/x",O_WRONLY|O_CREAT,0600)<0);
    if (!enabled) {
        ERROR(stat(ROOT,&st),ENOENT);
        CHECK(open(ROOT "/x",O_CREAT|O_RDWR,0600)<0);
        puts("[work] disabled mount absent initrd protected PASS");
        return;
    }
    CHECK(!stat(ROOT,&st) && S_ISDIR(st.st_mode) && (st.st_mode&0777)==0700);
    CHECK(!access(ROOT,R_OK|W_OK|X_OK) && !chdir(ROOT));
    char cwd[128];
    CHECK(getcwd(cwd,sizeof(cwd)) && !strcmp(cwd,ROOT));
    CHECK(!count_names(".",NULL));
    CHECK(open("missing/../x",O_CREAT|O_RDWR,0600)<0);
    CHECK(open("../Documents/LICENSE",O_CREAT|O_WRONLY,0600)<0);
    CHECK(open("sub/child",O_CREAT|O_RDWR,0600)<0);
    ERROR(open("bad\nname",O_CREAT|O_RDWR,0600),EINVAL);
    ERROR(open("bad\\name",O_CREAT|O_RDWR,0600),EINVAL);
    ERROR(open(".",O_RDWR),EISDIR);
    ERROR(rmdir(ROOT),EBUSY);
    ERROR(rename(LICENSE,"copy"),EXDEV);
    struct statfs fs;
    CHECK(!statfs(".",&fs) && fs.f_type==0x01021994 && fs.f_namelen==63 && fs.f_ffree==16);
    puts("[work] opt-in Work root noexec names initrd protected PASS");
}

static void io(void)
{
    int d=open(".",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    mode_t mask=umask(0027);
    int fd=openat(d,"RV32 note.txt",O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0777);
    umask(mask);
    struct stat st;
    CHECK(d>=0 && fd>=0 && fcntl(fd,F_GETFD)==FD_CLOEXEC);
    CHECK(!fstatat(d,"RV32 note.txt",&st,0) && S_ISREG(st.st_mode) && (st.st_mode&0777)==0640);
    CHECK(st.st_nlink==1 && st.st_size==0 && st.st_mtim.tv_sec>0);
    ERROR(access("RV32 note.txt",X_OK),EACCES);
    ERROR(open("RV32 note.txt",O_CREAT|O_EXCL|O_WRONLY,0600),EEXIST);
    ERROR(open("RV32 note.txt",O_DIRECTORY),ENOTDIR);
    ERROR(open("RV32 note.txt/",O_RDONLY),ENOTDIR);
    CHECK(write(fd,"hello",5)==5 && pwrite(fd,"!",1,5)==1 && lseek(fd,0,SEEK_CUR)==5);
    int copy=dup(fd);
    char data[12]={0};
    CHECK(copy>=0 && read(copy,data,1)==1 && data[0]=='!' && lseek(fd,0,SEEK_CUR)==6);
    struct iovec fail[]={{"lost",4},{BAD,2}};
    ERROR(writev(fd,fail,2),EFAULT);
    CHECK(lseek(fd,0,SEEK_CUR)==6);
    expect(fd,"hello!");
    CHECK(!ftruncate(copy,2) && !ftruncate(fd,8));
    CHECK(pwrite(copy,"x",1,10)==1 && pread(fd,data,11,0)==11);
    CHECK(!memcmp(data,"he\0\0\0\0\0\0\0\0x",11));
    ERROR(ftruncate(fd,16385),EFBIG);
    ERROR(pwrite(fd,"xx",2,16383),EFBIG);
    CHECK(!fstat(copy,&st) && st.st_size==11 && st.st_blocks==1);
    CHECK(!ftruncate(fd,0) && !fcntl(copy,F_SETFL,O_APPEND) && (fcntl(fd,F_GETFL)&O_APPEND));
    struct iovec lines[]={{"RV",2},{"32",2}};
    CHECK(writev(fd,lines,2)==4 && lseek(copy,0,SEEK_CUR)==4);
    CHECK(!fsync(fd) && !fdatasync(fd));
    int rd=openat(d,"RV32 note.txt",O_RDONLY);
    CHECK(rd>=0);
    ERROR(write(rd,"oops",4),EBADF);
    ERROR(ftruncate(rd,0),EINVAL);
    char first[3]={0},last[3]={0};
    struct iovec parts[]={{first,2},{last,2}};
    CHECK(readv(rd,parts,2)==4 && !strcmp(first,"RV") && !strcmp(last,"32"));
    int wr=openat(d,"RV32 note.txt",O_WRONLY|O_APPEND);
    CHECK(wr>=0);
    ERROR(read(wr,data,1),EBADF);
    CHECK(write(wr,"!",1)==1 && !close(wr));
    expect(rd,"RV32!");
    CHECK(!close(copy) && !close(rd) && !close(fd) && !unlinkat(d,"RV32 note.txt",0));
    CHECK(!close(d));
    puts("[work] openat umask dup append iov rollback seek sparse truncate sync PASS");
}

static void check_link(int fd,const char *suffix)
{
    char path[64],target[192]={0},expected[192];
    struct stat by_fd,by_path;
    snprintf(path,sizeof(path),"/proc/self/fd/%d",fd);
    snprintf(expected,sizeof(expected),ROOT "/%s",suffix);
    CHECK(readlink(path,target,sizeof(target)-1)==(ssize_t)strlen(expected) && !strcmp(target,expected));
    CHECK(!fstat(fd,&by_fd) && !stat(path,&by_path) && by_fd.st_ino==by_path.st_ino);
    ERROR(open(path,O_RDONLY),ENXIO);
}

static void replace(void)
{
    struct stat old,new;
    int d=open(".",O_RDONLY|O_DIRECTORY);
    int first=open("draft",O_RDWR|O_CREAT,0600);
    int second=open(".pending",O_RDWR|O_CREAT,0600);
    CHECK(d>=0 && first>=0 && second>=0 && write(first,"one",3)==3 && write(second,"two",3)==3);
    ERROR(syscall(SYS_renameat2,d,".pending",d,"draft",1),EEXIST);
    ERROR(syscall(SYS_renameat2,d,".pending",d,"draft",2),EINVAL);
    ERROR(rename(".pending",LICENSE),EXDEV);
    CHECK(!renameat(d,".pending",d,"draft"));
    CHECK(!fstat(first,&old) && !old.st_nlink && !stat("draft",&new) && new.st_nlink==1);
    CHECK(old.st_ino!=new.st_ino);
    check_link(first,"draft (deleted)");
    check_link(second,"draft");
    int now=open("draft",O_RDONLY);
    CHECK(now>=0 && !rename("draft","draft"));
    expect(now,"two");
    expect(first,"one");
    CHECK(!rename("draft","saved") && !unlink("saved"));
    ERROR(stat("saved",&new),ENOENT);
    check_link(now,"saved (deleted)");
    CHECK(!count_names(ROOT,NULL) && !close(second));
    expect(now,"two");
    CHECK(!close(now) && !close(first) && !close(d));
    puts("[work] rename replace old OFD readlink deleted final close PASS");
}

static uint64_t version(const struct stat *st)
{
    return (uint64_t)st->st_mtim.tv_sec*1000000000U+st->st_mtim.tv_nsec;
}

static void guarded_publish(void)
{
    struct caribe_work_publish request={.abi=CARIBE_WORK_ABI,.name="save.note"};
    struct stat old,next;
    int draft=open(".",O_TMPFILE|O_RDWR|O_CLOEXEC,0600);
    CHECK(draft>=0 && (fcntl(draft,F_GETFD)&FD_CLOEXEC));
    CHECK(write(draft,"first",5)==5 && !fstat(draft,&old) && !old.st_nlink);
    CHECK(!count_names(".",NULL));
    ERROR(ioctl(draft,CARIBE_WORK_PUBLISH,BAD),EFAULT);
    request.abi++;
    ERROR(ioctl(draft,CARIBE_WORK_PUBLISH,&request),EINVAL);
    request.abi--;
    strcpy(request.name,"../escape");
    CHECK(ioctl(draft,CARIBE_WORK_PUBLISH,&request)==-1);
    memset(request.name,0xff,sizeof(request.name));
    ERROR(ioctl(draft,CARIBE_WORK_PUBLISH,&request),EINVAL);
    memset(request.name,0,sizeof(request.name));
    strcpy(request.name,"save.note");
    CHECK(!ioctl(draft,CARIBE_WORK_PUBLISH,&request));
    ERROR(ioctl(draft,CARIBE_WORK_PUBLISH,&request),EINVAL);
    CHECK(!stat(request.name,&next) && next.st_ino==old.st_ino && version(&next)==version(&old));
    int second=open(ROOT,O_TMPFILE|O_RDWR,0600);
    CHECK(second>=0 && write(second,"second",6)==6 && !fsync(second));
    ERROR(ioctl(second,CARIBE_WORK_PUBLISH,&request),EEXIST);
    request.expected_ino=old.st_ino;
    request.expected_mtime_ns=version(&old);
    int external=open(request.name,O_WRONLY);
    CHECK(external>=0 && pwrite(external,"X",1,0)==1 && !close(external));
    ERROR(ioctl(second,CARIBE_WORK_PUBLISH,&request),ESTALE);
    expect(draft,"Xirst");
    CHECK(!stat(request.name,&next) && old.st_ino==next.st_ino && version(&next)>version(&old));
    request.expected_mtime_ns=version(&next);
    CHECK(!ioctl(second,CARIBE_WORK_PUBLISH,&request));
    expect(draft,"Xirst");
    int third=open(ROOT,O_TMPFILE|O_RDWR,0600);
    CHECK(third>=0 && write(third,"unsaved",7)==7);
    ERROR(ioctl(third,CARIBE_WORK_PUBLISH,&request),ESTALE);
    CHECK(!close(third) && count_names(".",NULL)==1);
    int current=open(request.name,O_RDONLY);
    CHECK(current>=0);
    expect(current,"second");
    CHECK(!close(current) && !unlink(request.name) && !close(second));
    ERROR(ioctl(draft,CARIBE_WORK_PUBLISH,&request),EINVAL);
    CHECK(!close(draft) && !count_names(".",NULL));
    puts("[work] unnamed publish create-only stale conflict rollback PASS");
}

static void capacity(void)
{
    char name[66];
    struct statfs fs;
    int fd[256],count=0;
    int held=open("held",O_RDWR|O_CREAT,0600);
    CHECK(held>=0 && write(held,"unchanged",9)==9);
    while (count<256 && (fd[count]=dup(held))>=0) ++count;
    CHECK(count>0 && count<256 && errno==EMFILE);
    ERROR(open("held",O_WRONLY|O_TRUNC),EMFILE);
    ERROR(open("absent",O_CREAT|O_RDWR,0600),EMFILE);
    while (count) CHECK(!close(fd[--count]));
    expect(held,"unchanged");
    CHECK(!unlink("held"));
    ERROR(open("absent",O_RDONLY),ENOENT);
    for (int n=0; n<15; ++n) {
        snprintf(name,sizeof(name),"file-%02d",n);
        int file=open(name,O_CREAT|O_EXCL|O_RDWR,0600);
        CHECK(file>=0 && !ftruncate(file,16384) && !close(file));
    }
    ERROR(open("full",O_CREAT|O_RDWR,0600),ENOSPC);
    CHECK(!fstatfs(held,&fs) && !fs.f_ffree && !fs.f_bfree);
    CHECK(!close(held));
    memset(name,'a',64);
    name[64]=0;
    ERROR(open(name,O_CREAT|O_RDWR,0600),ENAMETOOLONG);
    name[63]=0;
    int last=open(name,O_CREAT|O_EXCL|O_RDWR,0600);
    CHECK(last>=0 && !close(last) && count_names(ROOT,NULL)==16);
    DIR *dir=opendir(ROOT);
    CHECK(dir);
    struct dirent *entry;
    int n=0;
    while ((entry=readdir(dir))) {
        if (entry->d_name[0]=='.') continue;
        struct stat st;
        CHECK(entry->d_type==DT_REG && !fstatat(dirfd(dir),entry->d_name,&st,0));
        CHECK(st.st_ino==entry->d_ino && !unlinkat(dirfd(dir),entry->d_name,0));
        ++n;
    }
    rewinddir(dir);
    CHECK(n==16 && readdir(dir) && !closedir(dir) && !count_names(ROOT,NULL));
    puts("[work] EMFILE rollback slots=16 ENOSPC enumeration reclaim PASS");
}

static void directory(void)
{
    int d=open(".",O_RDONLY|O_DIRECTORY),other=dup(d);
    CHECK(d>=0 && other>=0);
    char record[24],name[]="a";
    for (int i=0; i<3; ++i) {
        name[0]='a'+i;
        int fd=openat(d,name,O_WRONLY|O_CREAT|O_EXCL,0600);
        CHECK(fd>=0 && !close(fd));
    }
    ERROR(syscall(SYS_getdents64,other,record,23),EINVAL);
    ERROR(syscall(SYS_getdents64,d,BAD,sizeof(record)),EFAULT);
    const char *names[]={".","..","a","b","c"};
    for (int n=0; n<5; ++n) {
        CHECK(syscall(SYS_getdents64,n%2 ? other : d,record,sizeof(record))==24);
        CHECK(!strcmp(record+19,names[n]));
        if (n>=2) CHECK(!unlinkat(other,names[n],0));
    }
    CHECK(!syscall(SYS_getdents64,d,record,sizeof(record)));
    CHECK(!lseek(other,0,SEEK_SET) && syscall(SYS_getdents64,d,record,sizeof(record))==24);
    CHECK(!strcmp(record+19,".") && !close(other) && !close(d));
    puts("[work] shared directory cursor small buffer holes rewind PASS");
}

static void publish(int version)
{
    int fd=open(".stage",O_CREAT|O_EXCL|O_WRONLY,0600);
    CHECK(fd>=0 && write(fd,&version,sizeof(version))==sizeof(version) && !close(fd));
    CHECK(!rename(".stage","current"));
}

static void snapshots(void)
{
    int ready[2],done[2],status;
    char token=1;
    publish(0);
    CHECK(!pipe(ready) && !pipe(done));
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        CHECK(!close(ready[1]) && !close(done[0]));
        for (int i=1; i<=64; ++i) {
            CHECK(read(ready[0],&token,1)==1);
            publish(i);
            CHECK(write(done[1],&token,1)==1);
        }
        CHECK(!close(ready[0]) && !close(done[1]));
        _exit(39);
    }
    CHECK(!close(ready[0]) && !close(done[1]));
    for (int i=1; i<=64; ++i) {
        int old=open("current",O_RDONLY),a,b;
        CHECK(old>=0 && write(ready[1],&token,1)==1 && read(done[0],&token,1)==1);
        int fresh=open("current",O_RDONLY);
        CHECK(fresh>=0 && read(old,&a,sizeof(a))==sizeof(a) && read(fresh,&b,sizeof(b))==sizeof(b));
        CHECK(a==i-1 && b==i && !close(old) && !close(fresh));
    }
    CHECK(!close(ready[1]) && !close(done[0]));
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==39);
    CHECK(!unlink("current"));
    printf("[work] child=%d rename=64 distinct snapshots PASS\n",(int)pid);
}

#define RECORDS 256
static void append(char tag)
{
    int fd=open("journal",O_WRONLY|O_APPEND);
    CHECK(fd>=0);
    for (int i=0; i<RECORDS; ++i) {
        char value[8];
        snprintf(value,sizeof(value),"%03d\n",i);
        struct iovec record[]={{&tag,1},{value,4}};
        CHECK(writev(fd,record,2)==5);
    }
    CHECK(!close(fd));
}

static void concurrent(void)
{
    int fd=open("journal",O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);
    CHECK(fd>=0);
    char number[16];
    snprintf(number,sizeof(number),"%d",fd);
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        execl("/tests/work","work","--append",number,(char*)NULL);
        _exit(90);
    }
    append('p');
    int status=0;
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==37);
    unsigned parent=0,child=0;
    char bytes[5*RECORDS*2+1];
    CHECK(read(fd,bytes,sizeof(bytes))==sizeof(bytes)-1);
    for (unsigned i=0; i<sizeof(bytes)-1; i+=5) {
        char expected[8];
        CHECK(bytes[i]=='p' || bytes[i]=='c');
        snprintf(expected,sizeof(expected),"%c%03u\n",bytes[i],bytes[i]=='p' ? parent++ : child++);
        CHECK(!memcmp(expected,bytes+i,5));
    }
    CHECK(parent==RECORDS && child==RECORDS && !close(fd) && !unlink("journal"));
    printf("[work] child=%d exec CLOEXEC append=512 contiguous ordered PASS\n",(int)pid);
}

int main(int argc,char **argv)
{
    setbuf(stdout,NULL);
    if (argc==3 && !strcmp(argv[1],"--append")) {
        ERROR(fcntl(atoi(argv[2]),F_GETFD),EBADF);
        append('c');
        return 37;
    }
    if (argc==2 && !strcmp(argv[1],"--disabled")) {
        boundaries(0);
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"--shadowed")) {
        int fd=open(ROOT "/original",O_RDONLY);
        char text[16]={0};
        CHECK(fd>=0 && read(fd,text,sizeof(text))==6 && !memcmp(text,"initrd",6) && !close(fd));
        CHECK(count_names(DESKTOP,"Work")==1 && count_names(ROOT,"original")==1);
        CHECK(open(ROOT "/new",O_CREAT|O_RDWR,0600)<0);
        CHECK(open(ROOT "/original",O_WRONLY|O_TRUNC)<0);
        ERROR(unlink(ROOT "/original"),EROFS);
        puts("[work] pre-existing initrd child preserved read-only PASS");
        return 0;
    }
    if (argc==2 && !strcmp(argv[1],"--shell")) {
        int fd=open(ROOT "/shell.note",O_RDONLY);
        CHECK(fd>=0);
        expect(fd,"from Bash\nappend\n");
        CHECK(!close(fd) && !unlink(ROOT "/shell.note"));
        puts("[work] Bash redirect append and independent reader PASS");
    } else CHECK(argc==1);
    boundaries(1);
    io();
    replace();
    guarded_publish();
    capacity();
    directory();
    concurrent();
    snapshots();
    CHECK(!count_names(ROOT,NULL));
    puts("[work] XNU volatile documents PASS");
    return 0;
}
