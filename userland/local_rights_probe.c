/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr,"[rights] FAIL %d: %s errno=%d\n",__LINE__,#x,errno); \
    exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
#define NOTE "/usr/lib/caribe.note"
enum { MAX_RIGHTS=8 };

_Static_assert(sizeof(struct msghdr)==28 && sizeof(struct cmsghdr)==12,"RV32 message ABI");

struct packet {
    struct msghdr msg;
    struct iovec vec[2];
    union {
        struct cmsghdr align;
        unsigned char bytes[CMSG_SPACE(10*sizeof(int))];
    } control;
    char bytes[32];
};

static struct msghdr *prepare(struct packet *p,const char *text,int fds[],unsigned count)
{
    size_t size=text ? strlen(text) : sizeof(p->bytes);
    CHECK(size<=sizeof(p->bytes) && count<=10);
    memset(p,0,sizeof(*p));
    if (text) memcpy(p->bytes,text,size);
    p->vec[0]=(struct iovec){p->bytes,size/2};
    p->vec[1]=(struct iovec){p->bytes+size/2,size-size/2};
    p->msg.msg_iov=p->vec;
    p->msg.msg_iovlen=2;
    if (count) {
        size_t bytes=count*sizeof(int);
        p->msg.msg_control=p->control.bytes;
        p->msg.msg_controllen=CMSG_SPACE(bytes);
        if (fds) {
            struct cmsghdr *c=CMSG_FIRSTHDR(&p->msg);
            CHECK(c);
            c->cmsg_len=CMSG_LEN(bytes);
            c->cmsg_type=SCM_RIGHTS;
            c->cmsg_level=SOL_SOCKET;
            memcpy(CMSG_DATA(c),fds,bytes);
        }
    }
    return &p->msg;
}

static int extract(struct packet *p,unsigned index,unsigned count)
{
    struct cmsghdr *c=CMSG_FIRSTHDR(&p->msg);
    int fd=-1;
    CHECK(index<count && c && c->cmsg_type==SCM_RIGHTS && c->cmsg_level==SOL_SOCKET);
    CHECK(p->msg.msg_controllen==CMSG_SPACE(count*sizeof(int)) &&
          c->cmsg_len==CMSG_LEN(count*sizeof(int)));
    memcpy(&fd,CMSG_DATA(c)+index*sizeof(int),sizeof(fd));
    CHECK(fd>=0);
    return fd;
}

static void pair(int s[2])
{
    CHECK(!socketpair(AF_UNIX,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0,s));
}

static void transfer(void)
{
    struct packet pkt;
    int s[2],status,fill[4];
    char data[32];
    pair(s);
    pid_t child=fork();
    CHECK(child>=0);
    if (!child) {
        CHECK(!close(s[0]));
        int file=open(NOTE,O_RDONLY|O_CLOEXEC);
        CHECK(file>=3 && read(file,data,7)==7 && !memcmp(data,"initrd-",7));
        CHECK(sendmsg(s[1],prepare(&pkt,"open",(int[]){file,file},2),0)==4);
        CHECK(read(file,data,7)==7 && !memcmp(data,"walker=",7));
        CHECK(!close(file) && !close(s[1]));
        _exit(23);
    }
    CHECK(!close(s[1]));
    /* A file opened by the child AFTER fork cannot have been inherited.
     * The receiver deliberately occupies the sender's descriptor numbers. */
    for (int i=0;i<4;i++) CHECK((fill[i]=dup(s[0]))>=3);
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==23);
    CHECK(recvmsg(s[0],prepare(&pkt,NULL,NULL,2),MSG_CMSG_CLOEXEC)==4);
    CHECK(!memcmp(pkt.bytes,"open",4) && !(pkt.msg.msg_flags&MSG_CTRUNC));
    int a=extract(&pkt,0,2),b=extract(&pkt,1,2);
    CHECK(a!=b && a>fill[3] && b>fill[3]);
    CHECK(fcntl(a,F_GETFD)==FD_CLOEXEC && fcntl(b,F_GETFD)==FD_CLOEXEC);
    CHECK(read(a,data,5)==5 && !memcmp(data,"cpio-",5));
    CHECK(!close(a));
    CHECK(read(b,data,7)==7 && !memcmp(data,"derived",7));
    CHECK(!close(b));
    for (int i=0;i<4;i++) CHECK(!close(fill[i]));
    CHECK(recvmsg(s[0],prepare(&pkt,NULL,NULL,2),0)==0 && !pkt.msg.msg_controllen);
    CHECK(!close(s[0]));
    printf("[rights] sender=%d exited=23 independent fd numbers shared offset CLOEXEC PASS\n",(int)child);
}

static void barrier(void)
{
    struct packet pkt;
    char data[16];
    int s[2],n;
    pair(s);
    int file=open(NOTE,O_RDONLY|O_CLOEXEC);
    CHECK(file>=3 && write(s[0],"pre",3)==3);
    CHECK(sendmsg(s[0],prepare(&pkt,"ABC",&file,1),0)==3);
    CHECK(write(s[0],"tail",4)==4 && !close(file));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,1),MSG_PEEK)==6);
    CHECK(!memcmp(pkt.bytes,"preABC",6));
    int peek=extract(&pkt,0,1);
    CHECK(fcntl(peek,F_GETFD)==0 && read(peek,data,3)==3 && !memcmp(data,"ini",3));
    CHECK(!ioctl(s[1],FIONREAD,&n) && n==10);
    CHECK(read(s[1],data,2)==2 && !memcmp(data,"pr",2));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,2),0)==4 && !memcmp(pkt.bytes,"eABC",4));
    int received=extract(&pkt,0,1);
    CHECK(received!=peek && !close(peek) && fcntl(received,F_GETFD)==0);
    CHECK(read(received,data,4)==4 && !memcmp(data,"trd-",4));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,1),0)==4 &&
          !memcmp(pkt.bytes,"tail",4) && !pkt.msg.msg_controllen);
    CHECK(sendmsg(s[0],prepare(&pkt,"xyz",&received,1),0)==3 && !close(received));
    struct msghdr *msg=prepare(&pkt,NULL,NULL,1);
    pkt.vec[0].iov_len=1;
    msg->msg_iovlen=1;
    CHECK(recvmsg(s[1],msg,0)==1 && pkt.bytes[0]=='x' && !close(extract(&pkt,0,1)));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,1),0)==2 &&
          !memcmp(pkt.bytes,"yz",2) && !pkt.msg.msg_controllen);
    CHECK(!close(s[0]) && !close(s[1]));
    puts("[rights] barrier peek duplicate partial receive control once PASS");
}

static void truncation(void)
{
    struct packet pkt;
    int s[2],p[2],fd[32],n=0;
    char c;
    pair(s);
    CHECK(!pipe2(p,O_NONBLOCK|O_CLOEXEC));
    int a[2]={p[1],p[1]};
    CHECK(sendmsg(s[0],prepare(&pkt,"a",a,2),0)==1);
    CHECK(sendmsg(s[0],prepare(&pkt,"b",a,2),0)==1);
    CHECK(sendmsg(s[0],prepare(&pkt,"c",a,2),0)==1);
    CHECK(sendmsg(s[0],prepare(&pkt,"d",a,2),0)==1 && !close(p[1]));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,1),0)==1 &&
          (pkt.msg.msg_flags&MSG_CTRUNC) && pkt.bytes[0]=='a');
    int writer=extract(&pkt,0,1);
    CHECK(!fcntl(writer,F_GETFD) && write(writer,"x",1)==1 && !close(writer));
    CHECK(read(p[0],&c,1)==1 && c=='x');
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,0),0)==1 &&
          (pkt.msg.msg_flags&MSG_CTRUNC) && !pkt.msg.msg_controllen && pkt.bytes[0]=='b');
    ERROR(read(p[0],&c,1),EAGAIN);
    while (n<32 && (fd[n]=dup(0))>=0) n++;
    CHECK(n>=2 && n<32 && errno==EMFILE);
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,2),0)==1 &&
          (pkt.msg.msg_flags&MSG_CTRUNC) && !pkt.msg.msg_controllen && pkt.bytes[0]=='c');
    CHECK(!close(fd[--n]));
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,2),0)==1 &&
          (pkt.msg.msg_flags&MSG_CTRUNC) && pkt.bytes[0]=='d');
    CHECK(extract(&pkt,0,1)==fd[n] && !close(fd[n]));
    CHECK(read(p[0],&c,1)==0 && !close(p[0]));
    while (n) CHECK(!close(fd[--n]));
    CHECK(!close(s[0]) && !close(s[1]));
    puts("[rights] control short absent full-table one-slot pipe EOF PASS");
}

static void failures(void)
{
    struct packet pkt;
    int s[2],p[2],n,ids[9];
    char c;
    pair(s);
    CHECK(!pipe2(p,O_NONBLOCK));
    for (int i=0;i<9;i++) ids[i]=p[1];
    ERROR(sendmsg(s[0],prepare(&pkt,"X",ids,9),0),EINVAL);
    ERROR(sendmsg(s[0],prepare(&pkt,"X",(int[]){p[1],-1},2),0),EBADF);
    ERROR(sendmsg(s[0],prepare(&pkt,"X",(int[]){p[1],s[0]},2),0),EOPNOTSUPP);
    struct msghdr *msg=prepare(&pkt,"XX",ids,2);
    CMSG_FIRSTHDR(msg)->cmsg_len=1;
    ERROR(sendmsg(s[0],msg,0),EINVAL);
    msg=prepare(&pkt,"XX",ids,2);
    CMSG_FIRSTHDR(msg)->cmsg_len++;
    ERROR(sendmsg(s[0],msg,0),EINVAL);
    msg=prepare(&pkt,"XX",ids,2);
    CMSG_FIRSTHDR(msg)->cmsg_type=SCM_CREDENTIALS;
    ERROR(sendmsg(s[0],msg,0),EOPNOTSUPP);
    msg=prepare(&pkt,"XX",ids,2);
    pkt.vec[1].iov_base=(void *)0x60000000;
    ERROR(sendmsg(s[0],msg,0),EFAULT);
    CHECK(sendmsg(s[0],prepare(&pkt,"",ids,2),0)==0);
    CHECK(!ioctl(s[1],FIONREAD,&n) && n==0);
    CHECK(sendmsg(s[0],prepare(&pkt,"OK",ids,1),0)==2 && !close(p[1]));
    msg=prepare(&pkt,NULL,NULL,1);
    msg->msg_control=(void *)0x60000000;
    ERROR(recvmsg(s[1],msg,0),EFAULT);
    msg=prepare(&pkt,NULL,NULL,1);
    pkt.vec[0].iov_base=(void *)0x60000000;
    ERROR(recvmsg(s[1],msg,0),EFAULT);
    CHECK(!ioctl(s[1],FIONREAD,&n) && n==2);
    CHECK(recvmsg(s[1],prepare(&pkt,NULL,NULL,1),0)==2 && !memcmp(pkt.bytes,"OK",2));
    CHECK(!close(extract(&pkt,0,1)));
    CHECK(read(p[0],&c,1)==0 && !close(p[0]));
    CHECK(!close(s[0]) && !close(s[1]));
    puts("[rights] malformed rollback EFAULT retry cycle refusal PASS");
}

static void discard(void)
{
    struct packet pkt;
    int s[2],p[2],ids[MAX_RIGHTS];
    char c;
    for (int how=0;how<3;how++) {
        pair(s);
        CHECK(!pipe2(p,O_NONBLOCK));
        for (int i=0;i<MAX_RIGHTS;i++) ids[i]=p[1];
        for (int i=0;i<8;i++) CHECK(sendmsg(s[0],prepare(&pkt,"Q",ids,MAX_RIGHTS),0)==1);
        ERROR(sendmsg(s[0],prepare(&pkt,"Q",ids,MAX_RIGHTS),0),EAGAIN);
        CHECK(!close(p[1]));
        ERROR(read(p[0],&c,1),EAGAIN);
        if (how==0) {
            for (int i=0;i<8;i++) CHECK(read(s[1],&c,1)==1 && c=='Q');
        } else if (how==1) CHECK(!shutdown(s[1],SHUT_RD));
        else CHECK(!close(s[1]));
        CHECK(read(p[0],&c,1)==0 && !close(p[0]));
        if (how!=2) CHECK(!close(s[1]));
        CHECK(!close(s[0]));
    }
    puts("[rights] queue=8 x 8 drop read shutdown last-close PASS");
}

int main(void)
{
    transfer();
    barrier();
    truncation();
    failures();
    discard();
    puts("[rights] SCM_RIGHTS PASS");
    return 0;
}
