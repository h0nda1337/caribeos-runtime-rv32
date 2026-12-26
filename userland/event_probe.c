/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/timerfd.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "[events] FAIL %d: %s errno=%d\n", __LINE__, #x, errno); \
    exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
#define TAG UINT64_C(0x1234567800000042)
#define MS 1000000LL
#define BAD ((void *)(uintptr_t)0xffffffff)

_Static_assert(sizeof(struct epoll_event)==16, "RV32 musl epoll_event");
_Static_assert(offsetof(struct epoll_event,data)==8, "RV32 musl epoll_data");

static uint64_t now(clockid_t id)
{
    struct timespec t;
    CHECK(!clock_gettime(id,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static struct timespec spec(uint64_t n)
{
    return (struct timespec){n/1000000000,n%1000000000};
}

static void ctl(int ep,int op,int fd,unsigned events,uint64_t data)
{
    struct epoll_event e={.events=events,.data.u64=data};
    CHECK(!epoll_ctl(ep,op,fd,&e));
}

static short poll_one(int fd,short events,int timeout)
{
    struct pollfd p={fd,events,0};
    int n=poll(&p,1,timeout);
    CHECK(n>=0 && n==!!p.revents);
    return p.revents;
}

static void counters(void)
{
    uint64_t v,b;
    struct iovec iov[3]={{&v,3},{NULL,0},{(char *)&v+3,5}};
    ERROR(eventfd(0,8),EINVAL);
    int fd=eventfd(2,EFD_SEMAPHORE|EFD_CLOEXEC|EFD_NONBLOCK);
    CHECK(fd>=3 && fcntl(fd,F_GETFD)==FD_CLOEXEC);
    CHECK((fcntl(fd,F_GETFL)&(O_NONBLOCK|O_ACCMODE))==(O_NONBLOCK|O_RDWR));
    CHECK(!eventfd_read(fd,&v) && v==1);
    CHECK(!eventfd_read(fd,&v) && v==1);
    ERROR(eventfd_read(fd,&v),EAGAIN);
    CHECK(!close(fd));
    fd=eventfd(0,EFD_NONBLOCK);
    CHECK(fd>=3 && poll_one(fd,POLLIN|POLLOUT,0)==POLLOUT);
    ERROR(eventfd_write(fd,UINT64_MAX),EINVAL);
    ERROR(read(fd,&v,7),EINVAL);
    ERROR(write(fd,&v,7),EINVAL);
    CHECK(!eventfd_write(fd,UINT64_MAX-1));
    CHECK(poll_one(fd,POLLIN|POLLOUT,0)==POLLIN);
    ERROR(eventfd_write(fd,1),EAGAIN);
    ERROR(syscall(SYS_read,fd,BAD,8),EFAULT);
    CHECK(!eventfd_read(fd,&v) && v==UINT64_MAX-1);
    v=TAG;
    CHECK(writev(fd,iov,3)==8);
    ERROR(syscall(SYS_write,fd,BAD,8),EFAULT);
    v=0;
    CHECK(readv(fd,iov,3)==8 && v==TAG);
    CHECK(!eventfd_write(fd,0));
    ERROR(eventfd_read(fd,&b),EAGAIN);
    CHECK(!close(fd));
    puts("[events] counter semaphore overflow iov rollback PASS");
}

static void watches(void)
{
    struct epoll_event e={.events=EPOLLIN}, out[3];
    int ep=epoll_create1(EPOLL_CLOEXEC);
    int a=eventfd(1,EFD_NONBLOCK), b=dup(a), alias=dup(ep);
    int file=open("/bin/bash",O_RDONLY);
    CHECK(ep>=3 && a>=3 && b>=3 && alias>=3 && file>=3);
    CHECK(fcntl(ep,F_GETFD)==FD_CLOEXEC && !fcntl(alias,F_GETFD));
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,file,&e),EPERM);
    CHECK(!close(file));
    ERROR(epoll_ctl(a,EPOLL_CTL_ADD,b,&e),EINVAL);
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,alias,&e),EINVAL);
    ERROR(epoll_ctl(ep,EPOLL_CTL_MOD,a,&e),ENOENT);
    ERROR(epoll_ctl(ep,EPOLL_CTL_DEL,a,NULL),ENOENT);
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,-1,&e),EBADF);
    ERROR(epoll_wait(ep,out,0,0),EINVAL);
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,a,BAD),EFAULT);
    e.events=EPOLLIN|EPOLLET;
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,a,&e),EOPNOTSUPP);
    e.events=EPOLLIN;
    ctl(ep,EPOLL_CTL_ADD,a,EPOLLIN|EPOLLONESHOT,TAG);
    ERROR(epoll_ctl(ep,EPOLL_CTL_ADD,a,&e),EEXIST);
    CHECK(!close(ep));
    ep=alias;
    CHECK(poll_one(ep,POLLIN,0)==POLLIN);
    ERROR(syscall(SYS_epoll_pwait,ep,(void *)0x1234,1,0,NULL,8),EFAULT);
    CHECK(epoll_wait(ep,out,1,0)==1 && out[0].events==EPOLLIN && out[0].data.u64==TAG);
    CHECK(!epoll_wait(ep,out,1,0));
    ctl(ep,EPOLL_CTL_MOD,a,EPOLLIN,TAG+1);
    ctl(ep,EPOLL_CTL_ADD,b,EPOLLIN,TAG+2);
    CHECK(epoll_wait(ep,out,1,0)==1);
    uint64_t first=out[0].data.u64;
    CHECK(epoll_wait(ep,out,1,0)==1 && out[0].data.u64!=first);
    CHECK(epoll_wait(ep,out,3,0)==2 && out[0].data.u64+out[1].data.u64==2*TAG+3);
    CHECK(!epoll_ctl(ep,EPOLL_CTL_DEL,b,NULL));
    CHECK(!close(a));
    int c=eventfd(1,0);
    CHECK(c>=3);
    if (c!=a) {
        CHECK(dup2(c,a)==a && !close(c));
        c=a;
    }
    ERROR(epoll_ctl(ep,EPOLL_CTL_DEL,c,NULL),ENOENT);
    ctl(ep,EPOLL_CTL_ADD,c,EPOLLIN,TAG+3);
    CHECK(epoll_wait(ep,out,3,0)==2);
    CHECK(!close(b));
    CHECK(epoll_wait(ep,out,3,0)==1 && out[0].data.u64==TAG+3);
    CHECK(!close(c) && !epoll_wait(ep,out,3,0) && !close(ep));
    for (int i=0;i<48;i++) {
        ep=epoll_create1(0);
        a=eventfd(i,0);
        CHECK(ep>=3 && a>=3 && !epoll_wait(ep,out,1,0));
        ctl(ep,EPOLL_CTL_ADD,a,EPOLLIN,TAG+i);
        CHECK(!close(ep) && !close(a));
    }
    puts("[events] epoll abi=16 data=8 level oneshot rollback dup reuse=48 PASS");
}

static void timers(void)
{
    struct itimerspec it={0},old={0};
    struct epoll_event e;
    struct timespec t;
    uint64_t t0,value;
    int ep=epoll_create1(0);
    ERROR(timerfd_create(-1,TFD_NONBLOCK),EINVAL);
    int fd=timerfd_create(CLOCK_MONOTONIC,TFD_CLOEXEC|TFD_NONBLOCK);
    CHECK(ep>=3 && fd>=3 && fcntl(fd,F_GETFD)==FD_CLOEXEC);
    ERROR(read(fd,&value,8),EAGAIN);
    CHECK(!timerfd_gettime(fd,&old) && !old.it_value.tv_sec && !old.it_value.tv_nsec);
    it.it_value.tv_nsec=1000000000;
    ERROR(timerfd_settime(fd,0,&it,NULL),EINVAL);
    it.it_value=spec(20*MS);
    ERROR(timerfd_settime(fd,8,&it,NULL),EINVAL);
    ERROR(timerfd_settime(fd,0,&it,BAD),EFAULT);
    CHECK(!timerfd_gettime(fd,&old) && !old.it_value.tv_sec && !old.it_value.tv_nsec);
    ctl(ep,EPOLL_CTL_ADD,fd,EPOLLIN,TAG);
    t0=now(CLOCK_MONOTONIC);
    CHECK(!timerfd_settime(fd,0,&it,&old));
    CHECK(!old.it_value.tv_sec && !old.it_value.tv_nsec);
    CHECK(poll_one(ep,POLLIN,2000)==POLLIN && now(CLOCK_MONOTONIC)-t0>=20*MS);
    CHECK(epoll_wait(ep,&e,1,0)==1 && e.events==EPOLLIN && e.data.u64==TAG);
    CHECK(read(fd,&value,8)==8 && value==1);
    CHECK(!epoll_wait(ep,&e,1,0));
    it.it_interval=spec(4*MS);
    it.it_value=spec(1*MS);
    CHECK(!timerfd_settime(fd,0,&it,NULL));
    CHECK(!poll(NULL,0,24));
    CHECK(read(fd,&value,8)==8 && value>=6);
    it=(struct itimerspec){0};
    CHECK(!timerfd_settime(fd,0,&it,&old) && old.it_interval.tv_nsec==4*MS);
    CHECK(poll_one(fd,POLLIN,5)==0);
    it.it_value=spec(5*MS);
    fd_set set;
    FD_ZERO(&set);
    FD_SET(fd,&set);
    t0=now(CLOCK_MONOTONIC);
    CHECK(!timerfd_settime(fd,0,&it,NULL));
    t=spec(1500*MS);
    CHECK(pselect(fd+1,&set,NULL,NULL,&t,NULL)==1 && FD_ISSET(fd,&set));
    CHECK(now(CLOCK_MONOTONIC)-t0>=5*MS && read(fd,&value,8)==8 && value==1);
    int32_t timer32[4]={0,0,0,5000000},old32[4]={-1,-1,-1,-1};
    CHECK(!syscall(86,fd,0,timer32,old32) && !old32[0] && !old32[3]);
    CHECK(epoll_wait(ep,&e,1,1500)==1 && e.data.u64==TAG);
    CHECK(!syscall(87,fd,old32) && !old32[2] && !old32[3]);
    CHECK(!close(fd) && !close(ep));
    fd=timerfd_create(CLOCK_REALTIME,0);
    CHECK(fd>=3);
    t0=now(CLOCK_REALTIME)+12*MS;
    it.it_value=spec(t0);
    CHECK(!timerfd_settime(fd,TFD_TIMER_ABSTIME,&it,NULL));
    CHECK(read(fd,&value,8)==8 && value==1 && now(CLOCK_REALTIME)>=t0);
    CHECK(!close(fd));
    puts("[events] timers mono realtime absolute interval disarm time32 time64 PASS");
}

static void timeouts(void)
{
    struct epoll_event e;
    sigset_t old,mask,restored;
    int ep=epoll_create1(0);
    CHECK(ep>=3 && !sigprocmask(SIG_SETMASK,NULL,&old));
    CHECK(!sigemptyset(&mask) && !sigaddset(&mask,SIGUSR1));
    ERROR(syscall(SYS_epoll_pwait,ep,&e,1,0,&mask,7),EINVAL);
    ERROR(syscall(SYS_epoll_pwait,ep,&e,1,0,BAD,8),EFAULT);
    int64_t duration[2]={0,1000000000};
    ERROR(syscall(SYS_epoll_pwait2,ep,&e,1,duration,NULL,8),EINVAL);
    uint64_t start=now(CLOCK_MONOTONIC);
    CHECK(!epoll_pwait(ep,&e,1,10,&mask));
    CHECK(now(CLOCK_MONOTONIC)-start>=10*MS);
    start=now(CLOCK_MONOTONIC);
    duration[1]=8*MS;
    CHECK(!syscall(SYS_epoll_pwait2,ep,&e,1,duration,&mask,8));
    CHECK(now(CLOCK_MONOTONIC)-start>=8*MS);
    CHECK(!sigprocmask(SIG_SETMASK,NULL,&restored));
    CHECK(sigismember(&old,SIGUSR1)==sigismember(&restored,SIGUSR1));
    CHECK(!close(ep));
    puts("[events] pwait pwait2 ppoll pselect deadlines mask PASS");
}

static volatile sig_atomic_t deliveries;

static void received(int sig)
{
    if (sig==SIGUSR1) deliveries++;
}

static void interrupt_waits(void)
{
    struct epoll_event e;
    struct sigaction action={.sa_handler=received};
    sigset_t blocked,old,mask,actual;
    int ep=epoll_create1(0);
    CHECK(ep>=3 && !sigemptyset(&action.sa_mask) && !sigaction(SIGUSR1,&action,NULL));
    CHECK(!sigemptyset(&blocked) && !sigaddset(&blocked,SIGUSR1));
    CHECK(!sigprocmask(SIG_BLOCK,&blocked,&old));
    mask=old;
    CHECK(!sigdelset(&mask,SIGUSR1));
    for (int i=0;i<3;i++) {
        struct timespec t=spec(250*MS);
        CHECK(!kill(getpid(),SIGUSR1) && deliveries==i);
        if (!i) ERROR(epoll_pwait(ep,&e,1,250,&mask),EINTR);
        if (i==1) ERROR(ppoll(NULL,0,&t,&mask),EINTR);
        if (i==2) ERROR(pselect(0,NULL,NULL,NULL,&t,&mask),EINTR);
        CHECK(deliveries==i+1);
        CHECK(!sigprocmask(SIG_SETMASK,NULL,&actual) && sigismember(&actual,SIGUSR1));
    }
    CHECK(!sigprocmask(SIG_SETMASK,&old,NULL) && !close(ep));
    puts("[events] masked SIGUSR1 EINTR handlers=3 restored PASS");
}

static void duplex(void)
{
    int p[2],sv[2],status,ep=epoll_create1(0);
    int send=eventfd(0,0),ack=eventfd(0,0);
    struct epoll_event e;
    uint64_t v;
    CHECK(ep>=3 && send>=3 && ack>=3 && !pipe(p));
    CHECK(!socketpair(AF_UNIX,SOCK_STREAM,0,sv));
    ctl(ep,EPOLL_CTL_ADD,send,EPOLLIN,TAG);
    pid_t child=fork();
    CHECK(child>=0);
    if (!child) {
        CHECK(!close(ep) && !close(p[0]) && !close(sv[0]));
        for (unsigned i=1;i<=128;i++) {
            CHECK(!eventfd_write(send,i));
            CHECK(!eventfd_read(ack,&v) && v==i);
        }
        CHECK(!close(p[1]) && !close(send) && !close(ack));
        CHECK(write(sv[1],"q",1)==1 && !close(sv[1]));
        _exit(31);
    }
    CHECK(!close(p[1]) && !close(sv[1]));
    for (unsigned i=1;i<=128;i++) {
        CHECK(epoll_wait(ep,&e,1,2500)==1 && e.data.u64==TAG && e.events==EPOLLIN);
        CHECK(!eventfd_read(send,&v) && v==i);
        CHECK(!eventfd_write(ack,i));
    }
    ctl(ep,EPOLL_CTL_ADD,p[0],EPOLLIN,TAG+1);
    CHECK(epoll_wait(ep,&e,1,2500)==1 && e.data.u64==TAG+1 && e.events==EPOLLHUP);
    CHECK(!close(p[0]));
    ctl(ep,EPOLL_CTL_ADD,sv[0],EPOLLIN|EPOLLRDHUP,TAG+2);
    CHECK(epoll_wait(ep,&e,1,2500)==1 && e.data.u64==TAG+2 && (e.events&EPOLLIN));
    char c;
    CHECK(read(sv[0],&c,1)==1 && c=='q');
    CHECK(epoll_wait(ep,&e,1,2500)==1 && e.data.u64==TAG+2 && (e.events&EPOLLRDHUP));
    CHECK(!close(sv[0]) && !close(send) && !close(ack));
    CHECK(!epoll_wait(ep,&e,1,0) && !close(ep));
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==31);
    printf("[events] child=%d duplex=128 pipe HUP UNIX RDHUP exit=31 PASS\n",child);
}

int main(void)
{
    counters();
    watches();
    timers();
    timeouts();
    interrupt_waits();
    duplex();
    puts("[events] XNU descriptor waits PASS");
    return 0;
}
