/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include "include/uapi/caribe_graphics.h"
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr,"[memfd] FAIL %d: %s errno=%d\n",__LINE__,#x,errno); \
    exit(1); \
} } while (0)
#define ERROR(x,e) CHECK((x)==-1 && errno==(e))
#define RW (PROT_READ|PROT_WRITE)
enum { PAGE=4096, LIMIT=512*PAGE };

static void usage(unsigned files,unsigned views,unsigned pages)
{
    char text[2048],expected[96];
    int fd=open("/proc/caribe/resources",O_RDONLY);
    CHECK(fd>=3);
    ssize_t n=read(fd,text,sizeof(text)-1);
    CHECK(n>0 && !close(fd));
    text[n]='\0';
    snprintf(expected,sizeof(expected)," memfds=%u memfd_views=%u memfd_pages=%u\n",
             files,views,pages);
    CHECK(strstr(text,expected)!=NULL);
}

static void basics(void)
{
    char scratch[64]={0},name[251],link[96];
    struct stat st;
    int fd,alias;
    ssize_t n;
    memset(name,'a',250);
    name[250]='\0';
    ERROR(memfd_create(name,0),EINVAL);
    ERROR(memfd_create("bad",0x80000000U),EINVAL);
    fd=memfd_create("pixels",MFD_CLOEXEC);
    CHECK(fd>=3 && fcntl(fd,F_GETFD)==FD_CLOEXEC && fcntl(fd,F_GETFL)==O_RDWR);
    CHECK(fcntl(fd,F_GET_SEALS)==F_SEAL_SEAL);
    ERROR(fcntl(fd,F_ADD_SEALS,F_SEAL_SHRINK),EPERM);
    CHECK(!fstat(fd,&st) && S_ISREG(st.st_mode) && !st.st_size);
    snprintf(scratch,sizeof(scratch),"/proc/self/fd/%d",fd);
    n=readlink(scratch,link,sizeof(link)-1);
    CHECK(n>0 && n<(int)sizeof(link));
    link[n]='\0';
    CHECK(!strcmp(link,"/memfd:pixels (deleted)"));
    ERROR(open(scratch,O_RDWR),ENXIO);
    usage(1,0,0);
    ERROR(ftruncate(fd,-1),EINVAL);
    ERROR(ftruncate(fd,(off_t)1<<32),EFBIG);
    ERROR(ftruncate(fd,LIMIT+1),EFBIG);
    CHECK(!ftruncate(fd,2*PAGE+9) && !fstat(fd,&st) && st.st_size==2*PAGE+9);
    CHECK(pread(fd,scratch,9,2*PAGE)==9 && !memcmp(scratch,(char[9]){0},9));
    CHECK(pwrite(fd,"abcd",4,PAGE-2)==4 && lseek(fd,0,SEEK_CUR)==0);
    alias=dup(fd);
    CHECK(alias>=3 && lseek(alias,PAGE-2,SEEK_SET)==PAGE-2);
    CHECK(read(fd,scratch,4)==4 && !memcmp(scratch,"abcd",4));
    CHECK(lseek(alias,-9,SEEK_END)==2*PAGE);
    struct iovec v[]={{"A",1},{"BC",2}};
    CHECK(writev(alias,v,2)==3 && lseek(fd,-3,SEEK_CUR)==2*PAGE);
    v[0].iov_base=scratch;
    v[1].iov_base=scratch+1;
    CHECK(readv(fd,v,2)==3 && !memcmp(scratch,"ABC",3));
    CHECK(!close(alias));
    CHECK(!ftruncate(fd,PAGE-1) && !ftruncate(fd,2*PAGE));
    CHECK(pread(fd,scratch,4,PAGE-2)==4 && !memcmp(scratch,"a\0\0\0",4));
    CHECK(pwrite(fd,"Z",1,2*PAGE+11)==1 && !fstat(fd,&st) && st.st_size==2*PAGE+12);
    CHECK(pread(fd,scratch,12,2*PAGE)==12 && scratch[11]=='Z' &&
          !memcmp(scratch,(char[11]){0},11));
    CHECK(!close(fd));
    usage(0,0,0);
    puts("[memfd] create truncate stat seek sparse vectors zero-fill PASS");
}

static void seals(void)
{
    int fd=memfd_create("sealed",MFD_ALLOW_SEALING);
    CHECK(fd>=3 && !ftruncate(fd,PAGE) && !fcntl(fd,F_GET_SEALS));
    ERROR(fcntl(fd,F_ADD_SEALS,0x1000),EINVAL);
    CHECK(mmap(NULL,PAGE,RW,MAP_SHARED,fd,PAGE)==MAP_FAILED && errno==EINVAL);
    CHECK(mmap(NULL,PAGE,PROT_READ|PROT_EXEC,MAP_SHARED,fd,0)==MAP_FAILED && errno==EINVAL);
    unsigned char *w=mmap(NULL,PAGE,RW,MAP_SHARED,fd,0);
    CHECK(w!=MAP_FAILED);
    w[0]=21;
    ERROR(ftruncate(fd,0),EBUSY);
    CHECK(!ftruncate(fd,2*PAGE) && w[0]==21);
    ERROR(fcntl(fd,F_ADD_SEALS,F_SEAL_WRITE|F_SEAL_SHRINK),EBUSY);
    CHECK(fcntl(fd,F_GET_SEALS)==0);
    int flags=F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_FUTURE_WRITE;
    CHECK(!fcntl(fd,F_ADD_SEALS,flags) && fcntl(fd,F_GET_SEALS)==flags);
    ERROR(ftruncate(fd,0),EPERM);
    ERROR(ftruncate(fd,3*PAGE),EPERM);
    ERROR(pwrite(fd,"X",1,0),EPERM);
    CHECK(mmap(NULL,PAGE,RW,MAP_SHARED,fd,0)==MAP_FAILED && errno==EPERM);
    unsigned char *r=mmap(NULL,PAGE,PROT_READ,MAP_SHARED,fd,0);
    CHECK(r!=MAP_FAILED && r!=w && r[0]==21);
    w[0]=42;
    __sync_synchronize();
    CHECK(r[0]==42);
    CHECK(!munmap(w,PAGE));
    CHECK(!fcntl(fd,F_ADD_SEALS,F_SEAL_WRITE|F_SEAL_SEAL));
    CHECK(fcntl(fd,F_GET_SEALS)==(flags|F_SEAL_WRITE|F_SEAL_SEAL));
    ERROR(fcntl(fd,F_ADD_SEALS,0),EPERM);
    ERROR(write(fd,"X",1),EPERM);
    ERROR(mprotect(r,PAGE,RW),EINVAL);
    CHECK(!close(fd) && r[0]==42);
    usage(1,1,2);
    CHECK(!munmap(r,PAGE));
    usage(0,0,0);
    puts("[memfd] shrink grow future-write write seal close-before-unmap PASS");
}

static void split(void)
{
    int fd=memfd_create("split",0),status;
    CHECK(fd>=3 && !ftruncate(fd,6*PAGE));
    volatile unsigned char *base=mmap(NULL,5*PAGE,RW,MAP_SHARED,fd,PAGE);
    CHECK(base!=MAP_FAILED);
    base[0]=7;
    base[4*PAGE]=9;
    unsigned char value;
    CHECK(pread(fd,&value,1,PAGE)==1 && value==7);
    CHECK(pread(fd,&value,1,5*PAGE)==1 && value==9);
    CHECK(!munmap((void *)(base+2*PAGE),PAGE) && !close(fd));
    usage(1,2,6);
    pid_t child=fork();
    CHECK(child>=0);
    if (!child) {
        CHECK(base[0]==7 && base[4*PAGE]==9);
        base[0]=17;
        base[4*PAGE]=19;
        __sync_synchronize();
        CHECK(!munmap((void *)base,2*PAGE));
        _exit(11);
    }
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==11);
    CHECK(base[0]==17 && base[4*PAGE]==19);
    usage(1,2,6);
    CHECK(!munmap((void *)(base+PAGE),PAGE));
    CHECK(!munmap((void *)(base+3*PAGE),PAGE));
    CHECK(base[0]==17 && base[4*PAGE]==19);
    CHECK(!munmap((void *)base,PAGE) && !munmap((void *)(base+4*PAGE),PAGE));
    usage(0,0,0);
    printf("[memfd] fork=%d offset=4096 split inherit child writes exit=11 PASS\n",(int)child);
}

enum { WIDTH=800, HEIGHT=600, FRAME=WIDTH*HEIGHT*4, BLOCKS=(FRAME+PAGE-1)/PAGE, ROUNDS=128 };

static int pass(int s,int fd)
{
    union { struct cmsghdr align; char space[CMSG_SPACE(sizeof(int))]; } control={0};
    char b='+';
    struct iovec vec={&b,1};
    struct msghdr m={.msg_iov=&vec,.msg_iovlen=1,
                     .msg_control=control.space,.msg_controllen=sizeof(control.space)};
    struct cmsghdr *h=CMSG_FIRSTHDR(&m);
    if (fd>=0) {
        h->cmsg_level=SOL_SOCKET;
        h->cmsg_type=SCM_RIGHTS;
        h->cmsg_len=CMSG_LEN(sizeof(int));
        memcpy(CMSG_DATA(h),&fd,sizeof(fd));
        CHECK(sendmsg(s,&m,MSG_NOSIGNAL)==1);
        return 0;
    }
    CHECK(recvmsg(s,&m,MSG_CMSG_CLOEXEC)==1 && b=='+' && !(m.msg_flags&MSG_CTRUNC));
    CHECK(CMSG_FIRSTHDR(&m)==h && h->cmsg_level==SOL_SOCKET && h->cmsg_type==SCM_RIGHTS);
    CHECK(h->cmsg_len==CMSG_LEN(sizeof(int)));
    memcpy(&fd,CMSG_DATA(h),sizeof(fd));
    return fd;
}

static int receive(int s)
{
    int fd=pass(s,-1);
    char num[12];
    struct stat st;
    CHECK(fd>=3 && fcntl(fd,F_GETFD)==FD_CLOEXEC);
    CHECK(!fstat(fd,&st) && st.st_size==FRAME);
    CHECK(fcntl(fd,F_GET_SEALS)==(F_SEAL_GROW|F_SEAL_SHRINK));
    ERROR(ftruncate(fd,PAGE),EPERM);
    volatile uint32_t *table=mmap(NULL,FRAME,RW,MAP_SHARED,fd,0);
    CHECK(table!=MAP_FAILED);
    for (unsigned i=0;i<ROUNDS;i++) {
        uint32_t index=0;
        CHECK(read(s,&index,sizeof(index))==sizeof(index) && index==i);
        unsigned slot=(i*37U%BLOCKS)*(PAGE/4);
        __sync_synchronize();
        CHECK(table[slot]==(0x11cc0000U|i));
        table[slot]=~table[slot];
        __sync_synchronize();
        CHECK(write(s,&index,sizeof(index))==sizeof(index));
    }
    char ready;
    CHECK(read(s,&ready,1)==1 && ready=='R');
    /* Distinct data per child and round, produced in the post-exec address space. */
    unsigned seed=(unsigned)getpid();
    for (unsigned y=0;y<HEIGHT;y++) for (unsigned x=0;x<WIDTH;x++) {
        unsigned r=(x+seed*11)&255, g=(y+seed*7)&255, b=((x>>2)^(y>>2)^seed)&255;
        table[y*WIDTH+x]=(r<<16)|(g<<8)|b;
    }
    __sync_synchronize();
    CHECK(!close(s));
    snprintf(num,sizeof(num),"%d",fd);
    execl("/tests/memfd","memfd","clean",num,(char *)NULL);
    return 98;
}

static void present(const volatile uint32_t *table)
{
    struct caribe_gfx_mode mode;
    struct caribe_gfx_blit blit={
        .abi=CARIBE_GFX_ABI, .width=WIDTH, .height=HEIGHT, .stride=4*WIDTH,
        .pixels=(uint32_t)(uintptr_t)table
    };
    int device=open("/dev/caribe-graphics",O_RDWR|O_CLOEXEC);
    CHECK(device>=3 && !ioctl(device,CARIBE_GFX_GET_MODE,&mode));
    CHECK(mode.width==WIDTH && mode.height==HEIGHT && mode.format==CARIBE_GFX_FORMAT_XRGB8888);
    CHECK(!ioctl(device,CARIBE_GFX_BLIT,&blit) && !ioctl(device,CARIBE_GFX_PRESENT,0));
    CHECK(!close(device));
    puts("[memfd] XRGB8888 800x600 child frame presented PASS");
}

static void passing(int graphics)
{
    int s[2],status;
    CHECK(!socketpair(AF_UNIX,SOCK_STREAM,0,s));
    pid_t child=fork();
    CHECK(child>=0);
    if (!child) {
        char num[12];
        CHECK(!close(s[0]));
        snprintf(num,sizeof(num),"%d",s[1]);
        execl("/tests/memfd","memfd","receive",num,(char *)NULL);
        _exit(99);
    }
    CHECK(!close(s[1]));
    int fd=memfd_create("post-fork-frame",MFD_ALLOW_SEALING);
    CHECK(fd>=3 && !ftruncate(fd,FRAME));
    volatile uint32_t *table=mmap(NULL,FRAME,RW,MAP_SHARED,fd,0);
    CHECK(table!=MAP_FAILED && !fcntl(fd,F_ADD_SEALS,F_SEAL_SHRINK|F_SEAL_GROW));
    CHECK(!pass(s[0],fd) && !close(fd));
    for (unsigned i=0;i<ROUNDS;i++) {
        unsigned slot=(i*37U%BLOCKS)*(PAGE/4);
        uint32_t reply;
        CHECK(table[slot]==0);
        table[slot]=0x11cc0000U|i;
        __sync_synchronize();
        CHECK(write(s[0],&i,sizeof(i))==sizeof(i));
        CHECK(read(s[0],&reply,sizeof(reply))==sizeof(reply) && reply==i);
        __sync_synchronize();
        CHECK(table[slot]==~(0x11cc0000U|i));
    }
    CHECK(write(s[0],"R",1)==1);
    CHECK(!close(s[0]));
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==29);
    usage(1,1,BLOCKS);
    unsigned seed=(unsigned)child;
    __sync_synchronize();
    CHECK(table[0]==(((seed*11)&255)<<16|((seed*7)&255)<<8|(seed&255)));
    if (graphics) present(table);
    CHECK(!munmap((void *)table,FRAME));
    usage(0,0,0);
    printf("[memfd] peer=%d exec twice SCM_RIGHTS pages=%u turns=%u exit=29 PASS\n",
           (int)child,BLOCKS,ROUNDS);
}

static void capacity(void)
{
    int a=memfd_create("first",0),b=memfd_create("second",0),c=memfd_create("last",0);
    struct stat st;
    CHECK(a>=3 && b>=3 && c>=3);
    CHECK(!ftruncate(a,LIMIT) && !ftruncate(b,LIMIT-PAGE));
    CHECK(pwrite(a,"!",1,0)==1 && pwrite(a,"!",1,LIMIT-1)==1);
    ERROR(ftruncate(c,2*PAGE),ENOMEM);
    CHECK(!fstat(c,&st) && !st.st_size);
    usage(3,0,1023);
    CHECK(!ftruncate(c,PAGE));
    usage(3,0,1024);
    ERROR(pwrite(c,"!",1,PAGE),ENOMEM);
    CHECK(!fstat(c,&st) && st.st_size==PAGE);
    CHECK(!close(a) && !ftruncate(c,LIMIT));
    unsigned char *p=mmap(NULL,LIMIT,RW,MAP_SHARED,c,0);
    CHECK(p!=MAP_FAILED);
    for (unsigned i=0;i<LIMIT;i+=PAGE) CHECK(!p[i] && !p[i+PAGE-1]);
    CHECK(!munmap(p,LIMIT) && !close(b) && !close(c));
    usage(0,0,0);
    puts("[memfd] pool=1024 exhaustion rollback zero-on-reuse PASS");
}

int main(int argc,char **argv)
{
    if (argc==3 && !strcmp(argv[1],"receive")) return receive(atoi(argv[2]));
    if (argc==3 && !strcmp(argv[1],"clean")) {
        ERROR(fcntl(atoi(argv[2]),F_GETFD),EBADF);
        usage(1,1,BLOCKS);
        return 29;
    }
    usage(0,0,0);
    basics();
    seals();
    split();
    passing(argc==2 && !strcmp(argv[1],"--video"));
    capacity();
    puts("[memfd] shared Sv32 PASS");
    return 0;
}
