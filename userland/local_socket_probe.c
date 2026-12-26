/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr,"[unix] FAIL %d: %s errno=%d\n",__LINE__,#x,errno); \
    exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
enum { CAP=8192, ROUNDS=64 };
static unsigned char data[CAP+17], buffer[CAP+17];

static void pair(int f[2], int flags)
{
    CHECK(socketpair(AF_UNIX,SOCK_STREAM|flags,0,f)==0);
    CHECK(f[0]>=3 && f[1]>f[0]);
}

static int ready(int fd, int events, int ms)
{
    struct pollfd p={fd,events,0};
    int n=poll(&p,1,ms);
    CHECK(n>=0 && n==!!p.revents);
    return p.revents;
}

static void credentials(int fd, pid_t pid)
{
    struct ucred cred={0};
    socklen_t len=sizeof(cred);
    CHECK(!getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&cred,&len) && len==sizeof(cred));
    CHECK(cred.pid==pid && cred.uid==geteuid() && cred.gid==getegid());
}

static void basics(void)
{
    int f[2],n,alias,amount=0;
    socklen_t len;
    struct sockaddr_un addr;
    struct stat st;
    char name[48],link[64];
    ERROR(socketpair(AF_INET,SOCK_STREAM,0,f),EAFNOSUPPORT);
    ERROR(socketpair(AF_UNIX,SOCK_DGRAM,0,f),ESOCKTNOSUPPORT);
    ERROR(socketpair(AF_UNIX,SOCK_STREAM,123,f),EPROTONOSUPPORT);
    ERROR(syscall(SYS_socketpair,AF_UNIX,SOCK_STREAM,0,(void *)-1),EFAULT);
    ERROR(getsockname(0,(void *)&addr,&(socklen_t){sizeof(addr)}),ENOTSOCK);
    pair(f,SOCK_NONBLOCK|SOCK_CLOEXEC);
    for (int i=0;i<2;i++) {
        CHECK(fcntl(f[i],F_GETFD)==FD_CLOEXEC);
        CHECK(fcntl(f[i],F_GETFL)==(O_NONBLOCK|O_RDWR));
        CHECK(!fstat(f[i],&st) && S_ISSOCK(st.st_mode));
        len=sizeof(addr);
        CHECK(!(i ? getpeername(f[i],(void *)&addr,&len) :
                  getsockname(f[i],(void *)&addr,&len)));
        CHECK(len==sizeof(sa_family_t) && addr.sun_family==AF_UNIX);
        len=sizeof(n);
        CHECK(!getsockopt(f[i],SOL_SOCKET,SO_TYPE,&n,&len) && n==SOCK_STREAM);
        credentials(f[i],getpid());
        CHECK(ready(f[i],POLLIN|POLLOUT,0)==POLLOUT);
        ERROR(read(f[i],buffer,1),EAGAIN);
    }
    snprintf(name,sizeof(name),"/proc/self/fd/%d",f[0]);
    n=readlink(name,link,sizeof(link));
    CHECK(n>=10 && n<(int)sizeof(link) && !memcmp(link,"socket:[",8) && link[n-1]==']');
    link[n]='\0';
    CHECK(!fstat(f[0],&st) && st.st_ino==strtoul(link+8,NULL,10));
    ERROR(open(name,O_RDWR),ENXIO);
    alias=dup(f[0]);
    CHECK(alias>=3 && fcntl(alias,F_GETFD)==0);
    CHECK(!fcntl(alias,F_SETFL,0) && fcntl(f[0],F_GETFL)==O_RDWR);
    n=1;
    CHECK(!ioctl(alias,FIONBIO,&n) && (fcntl(f[0],F_GETFL)&O_NONBLOCK));
    n=0;
    CHECK(!ioctl(f[0],FIONBIO,&n) && !(fcntl(alias,F_GETFL)&O_NONBLOCK));
    ERROR(recv(f[0],buffer,1,MSG_DONTWAIT),EAGAIN);
    CHECK(!close(f[0]) && send(alias,"ping",4,MSG_NOSIGNAL)==4);
    CHECK(recv(f[1],buffer,2,MSG_PEEK)==2 && !memcmp(buffer,"pi",2));
    CHECK(!ioctl(f[1],FIONREAD,&amount) && amount==4);
    ERROR(shutdown(alias,3),EINVAL);
    CHECK(!shutdown(alias,SHUT_WR));
    CHECK(ready(f[1],POLLIN|POLLRDHUP,0)==(POLLIN|POLLRDHUP));
    CHECK(read(f[1],buffer,8)==4 && !memcmp(buffer,"ping",4));
    CHECK(read(f[1],buffer,1)==0);
    ERROR(send(alias,"x",1,MSG_NOSIGNAL),EPIPE);
    CHECK(write(f[1],"y",1)==1 && read(alias,buffer,1)==1 && buffer[0]=='y');
    CHECK(!close(alias) && (ready(f[1],0,0)&POLLHUP));
    ERROR(send(f[1],"z",1,MSG_NOSIGNAL),EPIPE);
    CHECK(!close(f[1]));
    puts("[unix] stream flags peercred fstat procfd dup peek half-close PASS");
}

static volatile sig_atomic_t broken;

static void note_pipe(int sig)
{
    if (sig==SIGPIPE) broken++;
}

static void signals(void)
{
    struct sigaction act={0},old;
    int f[2];
    act.sa_handler=note_pipe;
    sigemptyset(&act.sa_mask);
    CHECK(!sigaction(SIGPIPE,&act,&old));
    pair(f,0);
    CHECK(!close(f[0]));
    ERROR(send(f[1],"x",1,MSG_NOSIGNAL),EPIPE);
    CHECK(broken==0);
    ERROR(write(f[1],"x",1),EPIPE);
    CHECK(broken==1 && !close(f[1]));
    CHECK(!sigaction(SIGPIPE,&old,NULL));
    puts("[unix] MSG_NOSIGNAL isolated SIGPIPE=1 PASS");
}

static void rings(void)
{
    int f[2],n;
    struct iovec bad[]={{data,2},{(void *)0x60000000,7}};
    struct iovec in[]={{data,6},{NULL,0},{data+6,31}};
    struct iovec out[]={{buffer,11},{buffer+11,26}};
    pair(f,SOCK_NONBLOCK);
    for (int i=0;i<(int)sizeof(data);i++) data[i]=(i*73u)^(i>>6);
    CHECK(write(f[0],data,sizeof(data))==CAP);
    CHECK(ready(f[0],POLLOUT,0)==0);
    ERROR(write(f[0],data,1),EAGAIN);
    CHECK(read(f[1],buffer,CAP-7)==CAP-7 && !memcmp(buffer,data,CAP-7));
    CHECK(ready(f[0],POLLOUT,0)==POLLOUT);
    CHECK(read(f[1],buffer,7)==7 && !memcmp(buffer,data+CAP-7,7));
    CHECK(write(f[0],data,CAP-9)==CAP-9 && read(f[1],buffer,CAP-9)==CAP-9);
    ERROR(writev(f[0],bad,2),EFAULT);
    CHECK(!ioctl(f[1],FIONREAD,&n) && n==0);
    CHECK(writev(f[0],in,3)==37);
    bad[0].iov_base=buffer;
    ERROR(readv(f[1],bad,2),EFAULT);
    CHECK(!ioctl(f[1],FIONREAD,&n) && n==37);
    CHECK(readv(f[1],out,2)==37 && !memcmp(data,buffer,37));
    CHECK(write(f[1],data,1)==1 && !shutdown(f[0],SHUT_RD));
    CHECK(read(f[0],buffer,1)==0);
    ERROR(send(f[1],data,1,MSG_NOSIGNAL),EPIPE);
    CHECK(!close(f[0]) && !close(f[1]));
    puts("[unix] backpressure=8192 wrap iovec rollback shutdown PASS");
}

static void pressure(void)
{
    int f[2],a[32],n=0;
    while (n<32 && (a[n]=dup(0))>=0) n++;
    CHECK(n>=2 && n<32 && errno==EMFILE);
    CHECK(!close(a[--n]));
    for (int i=0;i<32;i++) ERROR(socketpair(AF_UNIX,SOCK_STREAM,0,f),EMFILE);
    CHECK(!close(a[--n]));
    for (int i=0;i<32;i++) {
        pair(f,SOCK_NONBLOCK);
        ERROR(read(f[0],buffer,1),EAGAIN);
        CHECK(!close(f[0]) && !close(f[1]));
    }
    while (n) CHECK(!close(a[--n]));
    puts("[unix] EMFILE rollback=32 recycle=32 PASS");
}

static void conversation(void)
{
    int f[2],status=0;
    pid_t self=getpid(),child;
    pair(f,SOCK_CLOEXEC);
    CHECK(ready(f[0],POLLIN,15)==0);
    child=fork();
    CHECK(child>=0);
    if (!child) {
        CHECK(!close(f[0]));
        credentials(f[1],self);
        int own[2];
        CHECK(!setegid(33) && !seteuid(55));
        pair(own,0);
        credentials(own[1],getpid());
        CHECK(!close(own[0]) && !close(own[1]));
        struct ucred cred={0};
        socklen_t len=sizeof(cred);
        CHECK(!getsockopt(f[1],SOL_SOCKET,SO_PEERCRED,&cred,&len));
        CHECK(cred.pid==self && cred.uid==getuid() && cred.gid==getgid());
        for (unsigned i=0;i<ROUNDS;i++) {
            unsigned v=0;
            CHECK(read(f[1],&v,sizeof(v))==sizeof(v) && v==i);
            v=~v;
            CHECK(write(f[1],&v,sizeof(v))==sizeof(v));
        }
        CHECK(read(f[1],buffer,1)==0);
        CHECK(!close(f[1]));
        _exit(17);
    }
    CHECK(!close(f[1]));
    for (unsigned i=0;i<ROUNDS;i++) {
        unsigned v=0;
        CHECK(write(f[0],&i,sizeof(i))==sizeof(i));
        if (i%2) {
            fd_set rd;
            struct timespec limit={2,0};
            FD_ZERO(&rd);
            FD_SET(f[0],&rd);
            CHECK(pselect(f[0]+1,&rd,NULL,NULL,&limit,NULL)==1 && FD_ISSET(f[0],&rd));
        } else CHECK(ready(f[0],POLLIN,2000)==POLLIN);
        CHECK(read(f[0],&v,sizeof(v))==sizeof(v) && v==~i);
    }
    CHECK(!shutdown(f[0],SHUT_WR) && read(f[0],buffer,1)==0);
    CHECK(!close(f[0]));
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==17);
    printf("[unix] child=%d poll pselect duplex=%d exit=17 PASS\n",(int)child,ROUNDS);
}

static void inheritance(void)
{
    int f[2],status=0;
    pair(f,SOCK_CLOEXEC);
    pid_t child=fork();
    CHECK(child>=0);
    if (!child) {
        char left[12],right[12];
        snprintf(left,sizeof(left),"%d",f[0]);
        snprintf(right,sizeof(right),"%d",f[1]);
        CHECK(dup2(f[1],1)==1);
        execl("/tests/unix","unix","peer",left,right,(char *)NULL);
        _exit(99);
    }
    CHECK(!close(f[1]));
    CHECK(read(f[0],buffer,8)==4 && !memcmp(buffer,"exec",4));
    CHECK(read(f[0],buffer,1)==0 && !close(f[0]));
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==19);
    printf("[unix] exec=%d dup2 stdout CLOEXEC EOF exit=19 PASS\n",(int)child);
}

/* Keep Bash blocked in waitpid across both samples. Its own parser and
 * command history allocate pages while it is accepting commands. */
static unsigned pages(void)
{
    int fd=open("/proc/caribe/resources",O_RDONLY);
    CHECK(fd>=0);
    ssize_t n=read(fd,buffer,sizeof(buffer)-1);
    CHECK(n>0 && !close(fd));
    buffer[n]='\0';
    const char *p=strstr((char *)buffer," user_pages=");
    CHECK(p!=NULL);
    unsigned v=(unsigned)strtoul(p+12,NULL,10);
    CHECK(v!=0);
    return v;
}

int main(int argc,char **argv)
{
    if (argc==4 && !strcmp(argv[1],"peer")) {
        ERROR(fcntl(atoi(argv[2]),F_GETFD),EBADF);
        ERROR(fcntl(atoi(argv[3]),F_GETFD),EBADF);
        CHECK(write(1,"exec",4)==4);
        return 19;
    }
    unsigned before=pages();
    basics();
    signals();
    rings();
    pressure();
    conversation();
    inheritance();
    CHECK(pages()==before);
    puts("[unix] child backing pages returned PASS");
    puts("[unix] local IPC PASS");
    return 0;
}
