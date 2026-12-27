/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>
#include <include/uapi/caribe_work.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr,"[watch] FAIL %d: %s errno=%d\n",__LINE__,#x,errno); exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
#define BASE "/home/guest/Desktop"
#define WORK BASE "/Work"
#define EVENTS (IN_CREATE|IN_MODIFY|IN_CLOSE_WRITE|IN_MOVE|IN_DELETE)
#define BAD ((void *)(uintptr_t)0xffffffff)
#define TAG UINT64_C(0x431234560000abcd)
_Static_assert(sizeof(struct inotify_event)==16,"inotify wire size");
static _Alignas(8) unsigned char buf[2048];

static int pending(int fd)
{
    int n=-1;
    CHECK(!ioctl(fd,FIONREAD,&n) && n>=0);
    struct pollfd p={.fd=fd,.events=POLLIN|POLLOUT};
    CHECK(poll(&p,1,0)==!!n && p.revents==(n ? POLLIN : 0));
    return n;
}

static uint32_t record(int *offset,int wd,uint32_t mask,const char *name)
{
    struct inotify_event *e=(void *)(buf+*offset);
    size_t n=name ? strlen(name)+1 : 0, padded=(n+15U)&~15U;
    CHECK(e->wd==wd && e->mask==mask && e->len==padded);
    CHECK(!name || !memcmp(e->name,name,n));
    for(size_t i=n;i<padded;++i) CHECK(e->name[i]==0);
    CHECK(!!e->cookie==!!(mask&IN_MOVE));
    *offset+=sizeof(*e)+padded;
    return e->cookie;
}

static void queue(int fd)
{
    int wd=inotify_add_watch(fd,WORK,IN_CREATE|IN_ONLYDIR);
    CHECK(wd>0);
    ERROR(inotify_add_watch(fd,WORK,IN_MOVE|IN_MASK_CREATE),EEXIST);
    ERROR(inotify_add_watch(fd,WORK,IN_MOVE|IN_MASK_CREATE|IN_MASK_ADD),EINVAL);
    CHECK(inotify_add_watch(fd,WORK,IN_MOVE|IN_DELETE|IN_MASK_ADD)==wd);
    int dupfd=dup(fd);
    CHECK(dupfd>=0 && !pending(fd));
    ERROR(read(fd,buf,sizeof(buf)),EAGAIN);
    ERROR(write(fd,"x",1),EBADF);
    int out=open("before",O_CREAT|O_EXCL|O_WRONLY,0600);
    CHECK(out>=0 && write(out,"a",1)==1 && !close(out));
    CHECK(!rename("before","after") && !unlink("after"));
    CHECK(pending(dupfd)==128);
    ERROR(read(fd,buf,31),EINVAL);
    struct iovec split[]={{buf,5},{BAD,27}};
    ERROR(readv(dupfd,split,2),EFAULT);
    CHECK(pending(fd)==128);
    split[1].iov_base=buf+5;
    CHECK(readv(fd,split,2)==32);
    int pos=0;
    record(&pos,wd,IN_CREATE,"before");
    CHECK(pos==32 && pending(dupfd)==96);
    CHECK(read(dupfd,buf,63)==32);
    pos=0;
    uint32_t cookie=record(&pos,wd,IN_MOVED_FROM,"before");
    CHECK(read(fd,buf,sizeof(buf))==64);
    pos=0;
    CHECK(record(&pos,wd,IN_MOVED_TO,"after")==cookie);
    record(&pos,wd,IN_DELETE,"after");
    CHECK(pos==64 && !pending(fd));
    CHECK(!inotify_rm_watch(dupfd,wd) && pending(fd)==16);
    ERROR(inotify_rm_watch(fd,wd),EINVAL);
    int next=inotify_add_watch(fd,".",IN_CREATE|IN_ONESHOT);
    CHECK(next>0 && next!=wd);
    out=open("once",O_CREAT|O_WRONLY,0600);
    CHECK(out>=0 && !close(out) && !unlink("once"));
    CHECK(!close(dupfd) && read(fd,buf,sizeof(buf))==64);
    pos=0;
    record(&pos,wd,IN_IGNORED,NULL);
    record(&pos,next,IN_CREATE,"once");
    record(&pos,next,IN_IGNORED,NULL);
    CHECK(pos==64 && !pending(fd));
    ERROR(inotify_rm_watch(fd,next),EINVAL);
    puts("[watch] flags mask dup split readv rollback cookie ignored oneshot PASS");
}

static void publication(int fd)
{
    int wd=inotify_add_watch(fd,".",IN_ALL_EVENTS);
    CHECK(wd>0);
    struct caribe_work_publish req={.abi=CARIBE_WORK_ABI,.name="draft"};
    for(int i=0;i<2;++i) {
        int temp=open(".",O_TMPFILE|O_WRONLY,0600);
        CHECK(temp>=0 && write(temp,"v",1)==1 && !pending(fd));
        if(i) {
            ERROR(ioctl(temp,CARIBE_WORK_PUBLISH,&req),EEXIST);
            struct stat st;
            CHECK(!stat("draft",&st));
            req.expected_ino=st.st_ino;
            req.expected_mtime_ns=(uint64_t)st.st_mtim.tv_sec*1000000000U+st.st_mtim.tv_nsec;
            ++req.expected_mtime_ns;
            ERROR(ioctl(temp,CARIBE_WORK_PUBLISH,&req),ESTALE);
            --req.expected_mtime_ns;
            CHECK(!pending(fd));
        }
        CHECK(!ioctl(temp,CARIBE_WORK_PUBLISH,&req) && !close(temp));
        CHECK(read(fd,buf,sizeof(buf))==64);
        int pos=0;
        record(&pos,wd,i ? IN_MODIFY : IN_CREATE,"draft");
        record(&pos,wd,IN_CLOSE_WRITE,"draft");
    }
    int f=open("draft",O_RDONLY);
    char byte;
    CHECK(f>=0 && read(f,&byte,1)==1 && byte=='v' && !close(f));
    f=open("draft",O_RDWR);
    CHECK(f>=0 && !unlink("draft") && write(f,"a",1)==1 && !close(f));
    CHECK(read(fd,buf,sizeof(buf))==160);
    int pos=0;
    record(&pos,wd,IN_OPEN,"draft");
    record(&pos,wd,IN_ACCESS,"draft");
    record(&pos,wd,IN_CLOSE_NOWRITE,"draft");
    record(&pos,wd,IN_OPEN,"draft");
    record(&pos,wd,IN_DELETE,"draft");
    CHECK(pos==160 && !pending(fd));
    puts("[watch] silent staging stale rollback publish replace unlink PASS");
}

static void identify(struct caribe_work_publish *id)
{
    struct stat st;
    CHECK(!stat(id->name,&st));
    id->expected_ino=st.st_ino;
    id->expected_mtime_ns=(uint64_t)st.st_mtim.tv_sec*1000000000U+st.st_mtim.tv_nsec;
}

static void guarded(int fd)
{
    int wd=inotify_add_watch(fd,".",IN_MOVE|IN_DELETE);
    int dir=open(".",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    int parent=open(BASE,O_DIRECTORY|O_RDONLY);
    int src=open("old",O_CREAT|O_EXCL|O_RDWR,0600);
    int dst=open("busy",O_CREAT|O_EXCL|O_RDWR,0600);
    CHECK(wd>0 && dir>=0 && parent>=0 && src>=0 && dst>=0);
    CHECK(write(src,"a",1)==1 && write(dst,"b",1)==1);
    struct caribe_work_move req={.source={.abi=CARIBE_WORK_ABI,.name="old"},.destination="busy"};
    struct caribe_work_publish *id=&req.source;
    ERROR(ioctl(parent,CARIBE_WORK_MOVE,&req),ENOTTY);
    ERROR(ioctl(src,CARIBE_WORK_REMOVE,id),ENOTTY);
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,BAD),EFAULT);
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,BAD),EFAULT);
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,id),EINVAL);
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),EINVAL);
    identify(id);
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),EEXIST);
    strcpy(req.destination,"..");
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),EINVAL);
    strcpy(req.destination,"../escape");
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),ENOENT);
    memset(req.destination,'z',sizeof(req.destination));
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),EINVAL);
    memset(req.destination,0,sizeof(req.destination));
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),EINVAL);
    strcpy(req.destination,"new");
    ++id->abi;
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,id),EINVAL);
    --id->abi;
    CHECK(write(src,"c",1)==1);
    ERROR(ioctl(dir,CARIBE_WORK_MOVE,&req),ESTALE);
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,id),ESTALE);
    CHECK(!pending(fd));
    identify(id);
    CHECK(!ioctl(dir,CARIBE_WORK_MOVE,&req));
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,id),ESTALE);
    CHECK(read(fd,buf,sizeof(buf))==64);
    int pos=0;
    uint32_t cookie=record(&pos,wd,IN_MOVED_FROM,"old");
    CHECK(cookie==record(&pos,wd,IN_MOVED_TO,"new") && pos==64);
    strcpy(id->name,"new");
    CHECK(!ioctl(dir,CARIBE_WORK_REMOVE,id));
    int other=open("new",O_CREAT|O_EXCL|O_WRONLY,0600);
    CHECK(other>=0 && !close(other));
    ERROR(ioctl(dir,CARIBE_WORK_REMOVE,id),ESTALE);
    CHECK(read(fd,buf,sizeof(buf))==32);
    pos=0;
    record(&pos,wd,IN_DELETE,"new");
    CHECK(!pending(fd) && lseek(src,0,SEEK_SET)==0 && read(src,buf,2)==2 && !memcmp(buf,"ac",2));
    CHECK(lseek(dst,0,SEEK_SET)==0 && read(dst,buf,1)==1 && buf[0]=='b');
    CHECK(!close(parent) && !close(dir) && !close(src) && !close(dst));
    CHECK(!inotify_rm_watch(fd,wd) && read(fd,buf,sizeof(buf))==16);
    CHECK(!unlink("new") && !unlink("busy"));
    puts("[watch] guarded move remove stale no-clobber open-unlinked PASS");
}

static void overflow(int fd)
{
    int wd=inotify_add_watch(fd,WORK,IN_CREATE|IN_DELETE);
    CHECK(wd>0);
    for(int i=0;i<64;++i) {
        int f=open("loop",O_WRONLY|O_CREAT|O_EXCL,0600);
        CHECK(f>=0 && !close(f) && !unlink("loop"));
    }
    CHECK(pending(fd)==16*32+16 && read(fd,buf,sizeof(buf))==16*32+16);
    int pos=0;
    for(int i=0;i<8;++i) {
        record(&pos,wd,IN_CREATE,"loop");
        record(&pos,wd,IN_DELETE,"loop");
    }
    record(&pos,-1,IN_Q_OVERFLOW,NULL);
    CHECK(pos==16*32+16 && !pending(fd));
    CHECK(!inotify_rm_watch(fd,wd) && read(fd,buf,sizeof(buf))==16);
    wd=inotify_add_watch(fd,".",IN_MODIFY|IN_CLOSE_WRITE);
    int f=open("again",O_CREAT|O_WRONLY,0600);
    CHECK(f>=0 && wd>0);
    for(int i=0;i<64;++i) CHECK(write(f,"v",1)==1);
    CHECK(!close(f) && !unlink("again") && read(fd,buf,sizeof(buf))==64);
    pos=0;
    record(&pos,wd,IN_MODIFY,"again");
    record(&pos,wd,IN_CLOSE_WRITE,"again");
    CHECK(!pending(fd));
    puts("[watch] overflow marker rescan coalescing recovery PASS");
}

static void cross(int fd)
{
    int ep=epoll_create1(EPOLL_CLOEXEC), sync[2];
    int wd=inotify_add_watch(fd,WORK,EVENTS);
    struct epoll_event ev={.events=EPOLLIN,.data.u64=TAG};
    CHECK(ep>=0 && wd>0 && !pipe(sync) && !epoll_ctl(ep,EPOLL_CTL_ADD,fd,&ev));
    int alias=dup(fd);
    CHECK(alias>=0 && !close(fd) && !fcntl(alias,F_SETFL,0));
    CHECK(!(fcntl(alias,F_GETFL)&O_NONBLOCK));
    pid_t child=fork();
    CHECK(child>=0);
    char ch=0;
    if(!child) {
        CHECK(!close(alias) && !close(ep) && !close(sync[1]));
        CHECK(read(sync[0],&ch,1)==1);
        usleep(15000);
        int out=open("remote",O_WRONLY|O_CREAT|O_EXCL,0600);
        CHECK(out>=0 && write(out,"data",4)==4 && !close(out));
        CHECK(!rename("remote","moved"));
        CHECK(read(sync[0],&ch,1)==1 && !close(sync[0]));
        usleep(15000);
        CHECK(!unlink("moved"));
        _exit(43);
    }
    CHECK(!close(sync[0]) && write(sync[1],"a",1)==1);
    CHECK(epoll_wait(ep,&ev,1,3000)==1 && ev.events==EPOLLIN && ev.data.u64==TAG);
    int pos=0, got=0;
    while(got<160) {
        ssize_t n=read(alias,buf+got,160-got);
        CHECK(n>0);
        got+=n;
    }
    record(&pos,wd,IN_CREATE,"remote");
    record(&pos,wd,IN_MODIFY,"remote");
    record(&pos,wd,IN_CLOSE_WRITE,"remote");
    uint32_t cookie=record(&pos,wd,IN_MOVED_FROM,"remote");
    CHECK(record(&pos,wd,IN_MOVED_TO,"moved")==cookie);
    CHECK(pos==160 && !epoll_wait(ep,&ev,1,0));
    CHECK(write(sync[1],"b",1)==1 && !close(sync[1]));
    CHECK(read(alias,buf,sizeof(buf))==32);
    pos=0;
    record(&pos,wd,IN_DELETE,"moved");
    int status;
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==43);
    CHECK(!close(alias));
    for(int i=0;i<48;++i) {
        fd=inotify_init1(IN_NONBLOCK);
        CHECK(fd>=0 && !pending(fd) && inotify_add_watch(fd,WORK,IN_CREATE)==1);
        CHECK(!epoll_wait(ep,&ev,1,0) && !close(fd));
    }
    CHECK(!close(ep));
    printf("[watch] child=%d epoll blocking read last close reuse=48 PASS\n",(int)child);
}

int main(void)
{
    setbuf(stdout,NULL);
    ERROR(inotify_init1(1),EINVAL);
    int fd=inotify_init1(IN_NONBLOCK|IN_CLOEXEC);
    CHECK(fd>=0 && (fcntl(fd,F_GETFD)&FD_CLOEXEC) && (fcntl(fd,F_GETFL)&O_NONBLOCK));
    ERROR(inotify_add_watch(fd,BASE,IN_CREATE),ENOTSUP);
    ERROR(inotify_add_watch(fd,WORK "/missing",IN_OPEN),ENOENT);
    if(chdir(WORK)) {
        CHECK(errno==ENOENT);
        ERROR(inotify_add_watch(fd,WORK,IN_CREATE),ENOENT);
        CHECK(!pending(fd) && !close(fd));
        puts("[watch] no phantom initrd watch PASS");
        return 0;
    }
    ERROR(inotify_add_watch(fd,WORK,0),EINVAL);
    queue(fd);
    publication(fd);
    guarded(fd);
    overflow(fd);
    cross(fd);
    puts("[watch] XNU Work directory events PASS");
    return 0;
}
