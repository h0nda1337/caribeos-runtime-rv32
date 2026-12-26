/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/select.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static void check(int ok, const char *stage)
{
    if (!ok) {
        fprintf(stderr,"[pty] FAIL %s errno=%d\n",stage,errno);
        exit(1);
    }
}

static void devices(int enabled)
{
    int master=0,pts=0,child=0;
    struct dirent *e;
    struct stat st;
    DIR *dir=opendir("/dev");
    check(dir!=NULL,"list dev");
    while ((e=readdir(dir))) {
        if (strcmp(e->d_name,"ptmx") && strcmp(e->d_name,"pts")) continue;
        check(fstatat(dirfd(dir),e->d_name,&st,0)==0 && st.st_ino==e->d_ino,"device inode");
        if (!strcmp(e->d_name,"ptmx")) {
            check(e->d_type==DT_CHR && S_ISCHR(st.st_mode),"ptmx character");
            master++;
        } else {
            check(e->d_type==DT_DIR && S_ISDIR(st.st_mode),"pts directory");
            pts++;
        }
    }
    check(closedir(dir)==0 && master==enabled && pts==enabled,"opt-in directory entries");
    dir=opendir("/dev/pts");
    if (!enabled) {
        check(!dir && errno==ENOENT,"no pts directory");
        return;
    }
    check(dir!=NULL,"open pts");
    while ((e=readdir(dir))) {
        if (!strcmp(e->d_name,".") || !strcmp(e->d_name,"..")) continue;
        check(!strcmp(e->d_name,"0") && e->d_type==DT_CHR &&
              !fstatat(dirfd(dir),"../pts/./0",&st,0) && S_ISCHR(st.st_mode) &&
              st.st_ino==e->d_ino,"relative slave metadata");
        child++;
    }
    check(!closedir(dir) && child==1,"one slave device");
    puts("[pty] getdents ptmx pts relative slave inode PASS");
}

static int pair(int *slave)
{
    int fd=posix_openpt(O_RDWR|O_NOCTTY|O_NONBLOCK);
    int lock=0;
    char name[32];
    check(fd>=3, "posix_openpt");
    check(ioctl(fd,TIOCGPTLCK,&lock)==0 && lock==1, "default slave lock");
    check(ptsname_r(fd,name,sizeof(name))==0 && !strcmp(name,"/dev/pts/0"), "ptsname_r");
    check(open(name,O_RDWR|O_NOCTTY)==-1 && errno==EIO, "locked slave refused");
    check(grantpt(fd)==0 && unlockpt(fd)==0, "grantpt/unlockpt");
    *slave=open(name,O_RDWR|O_NOCTTY);
    check(*slave>=3 && isatty(*slave) && isatty(fd), "terminal descriptors");
    return fd;
}

static long long now_ms(void)
{
    struct timespec t;
    check(clock_gettime(CLOCK_MONOTONIC,&t)==0,"clock");
    return (long long)t.tv_sec*1000 + t.tv_nsec/1000000;
}

static void timeouts(void)
{
    int s,m=pair(&s);
    struct termios raw;
    struct pollfd p={m,POLLIN,0};
    char b[4];
    long long start=now_ms();
    check(poll(&p,1,30)==0 && now_ms()-start>=25,"poll timeout");
    check(tcgetattr(s,&raw)==0,"get raw");
    cfmakeraw(&raw);
    raw.c_cc[VMIN]=0;
    raw.c_cc[VTIME]=1;
    check(tcsetattr(s,TCSANOW,&raw)==0,"set deadline");
    start=now_ms();
    check(read(s,b,sizeof(b))==0 && now_ms()-start>=95,"empty VTIME");
    raw.c_cc[VMIN]=3;
    check(tcsetattr(s,TCSANOW,&raw)==0 && write(m,"xy",2)==2,"arm interbyte");
    start=now_ms();
    check(read(s,b,sizeof(b))==2 && !memcmp(b,"xy",2) && now_ms()-start>=95,"VMIN interbyte");
    close(s);
    close(m);
    puts("[pty] poll VTIME and interbyte VMIN deadlines PASS");
}

static void discipline(void)
{
    int s,m=pair(&s);
    struct termios old,raw,uart,after;
    struct stat st;
    struct winsize w={22,63,504,352},got={0};
    char b[256];
    int amount=0,alias;
    check(tcgetattr(0,&uart)==0 && tcgetattr(s,&old)==0 && (old.c_lflag&ICANON),"termios");
    check(fstat(s,&st)==0 && S_ISCHR(st.st_mode) && stat("/dev/pts/0",&st)==0 &&
          S_ISCHR(st.st_mode),"character device stat");
    check(posix_openpt(O_RDWR|O_NOCTTY)==-1 && errno==EBUSY,"master exclusive");
    check(read(m,b,sizeof(b))<0 && errno==EAGAIN,"master nonblocking");
    check(ioctl(m,TIOCSWINSZ,&w)==0 && ioctl(s,TIOCGWINSZ,&got)==0 &&
          !memcmp(&got,&w,sizeof(w)),"winsize");
    check(write(m,"ax",2)==2 && ioctl(s,FIONREAD,&amount)==0 && amount==0,"canonical partial");
    check(write(m,"\177b\r",3)==3 && ioctl(s,FIONREAD,&amount)==0 && amount==3 &&
          read(s,b,sizeof(b))==3 && !memcmp(b,"ab\n",3),"erase and line commit");
    check(read(m,b,sizeof(b))==8 && !memcmp(b,"ax\b \bb\r\n",8),"echo discipline");
    check(write(m,"\004",1)==1 && read(s,b,sizeof(b))==0,"canonical EOF");
    raw=old;
    cfmakeraw(&raw);
    check(tcsetattr(s,TCSAFLUSH,&raw)==0 && tcgetattr(0,&after)==0 &&
          uart.c_lflag==after.c_lflag && uart.c_iflag==after.c_iflag &&
          uart.c_oflag==after.c_oflag,"UART isolation");
    struct iovec v[]={{"A\n",2},{"\0B",2}},r[]={{b,2},{b+2,2}};
    check(writev(s,v,2)==4 && readv(m,r,2)==4 && !memcmp(b,"A\n\0B",4),"writev/readv");
    check(write(m,"\003\r",2)==2 && read(s,b,2)==2 && !memcmp(b,"\003\r",2) &&
          read(m,b,1)<0 && errno==EAGAIN,"raw no echo");

    check(fcntl(s,F_SETFL,O_NONBLOCK)==0,"nonblocking slave");
    unsigned total=0;
    for(;;) {
        memset(b,(int)(total/sizeof(b)),sizeof(b));
        ssize_t n=write(s,b,sizeof(b));
        if (n<0 && errno==EAGAIN) break;
        check(n==(ssize_t)sizeof(b) && total<16384,"bounded output");
        total+=(unsigned)n;
    }
    check(total==8192,"backpressure size");
    for(unsigned pos=0;pos<total;pos+=sizeof(b)) {
        check(read(m,b,sizeof(b))==(ssize_t)sizeof(b),"drain count");
        for(unsigned i=0;i<sizeof(b);i++) check((unsigned char)b[i]==pos/sizeof(b),"drain order");
    }
    alias=dup(s);
    check(alias>=0 && !close(s) && write(alias,"z",1)==1 &&
          read(m,b,1)==1 && b[0]=='z',"dup retains endpoint");
    check(!close(alias) && read(m,b,1)==-1 && errno==EIO,"last slave close");
    struct pollfd p={m,POLLIN,0};
    check(poll(&p,1,0)==1 && (p.revents&POLLHUP),"master HUP");
    check(!close(m),"master close");
    puts("[pty] discipline canonical/EOF raw echo vector-IO backpressure=8192 UART-isolated last-close PASS");
}

static void typeahead(void)
{
    int s,m=pair(&s),n;
    struct termios cooked,raw;
    char b[64];
    check(!ttyname_r(s,b,sizeof(b)) && !strcmp(b,"/dev/pts/0"),"slave ttyname");
    check(!tcgetattr(s,&cooked) && !fcntl(s,F_SETFL,O_NONBLOCK),"typeahead setup");
    cooked.c_lflag&=~ECHO;
    raw=cooked;
    cfmakeraw(&raw);
    for(int mode=0;mode<2;++mode) {
        check(!tcsetattr(s,TCSANOW,&cooked) && write(m,"abc\nxy",6)==6 &&
              !ioctl(s,FIONREAD,&n) && n==4,"partial cooked input");
        check(!tcsetattr(s,mode?TCSADRAIN:TCSANOW,&raw) && !ioctl(s,FIONREAD,&n) && n==6 &&
              write(m,"z",1)==1 && read(s,b,sizeof(b))==7 && !memcmp(b,"abc\nxyz",7),
              "cooked to raw preserves pending bytes");
        check(write(m,"raw",3)==3 && !tcsetattr(s,TCSANOW,&cooked) && write(m,"next\n",5)==5 &&
              read(s,b,sizeof(b))==3 && !memcmp(b,"raw",3) &&
              read(s,b,sizeof(b))==5 && !memcmp(b,"next\n",5),"raw and next line stay separate");
        check(write(m,"done\npartial",12)==12 && !tcsetattr(s,TCSAFLUSH,&raw) &&
              read(s,b,sizeof(b))==-1 && errno==EAGAIN,"explicit flush clears both queues");
        check(!tcsetattr(s,TCSANOW,&cooked) && write(m,"\004",1)==1 && !tcsetattr(s,TCSANOW,&raw) &&
              write(m,"q",1)==1 && read(s,b,sizeof(b))==1 && b[0]=='q',"EOF cannot pin raw input");
    }
    char ring[2048];
    for(unsigned i=0;i<sizeof(ring);++i) ring[i]=(char)(i%127);
    ring[sizeof(ring)-1]='x';
    check(write(m,ring,2047)==2047 && !tcsetattr(s,TCSANOW,&cooked) &&
          write(m,"x",1)==1 && write(m,"y",1)<0 && errno==EAGAIN,
          "canonical tail at full ring");
    check(!tcsetattr(s,TCSANOW,&raw) && !ioctl(s,FIONREAD,&n) && n==2048,
          "full ring exposes exact accepted prefix");
    for(unsigned pos=0;pos<sizeof(ring);pos+=sizeof(b))
        check(read(s,b,sizeof(b))==(ssize_t)sizeof(b) && !memcmp(b,ring+pos,sizeof(b)),
              "full ring typeahead unchanged");
    check(!close(s) && !close(m),"typeahead close");
    puts("[pty] ttyname typeahead NOW DRAIN FLUSH raw boundary EOF ring=2048 PASS");
}

static void await_text(int m,const char *marker)
{
    char bytes[4096];
    int used=0;
    for (;;) {
        struct pollfd p={m,POLLIN,0};
        int rc=poll(&p,1,5000);
        if (rc<0 && errno==EINTR) continue;
        if (rc<=0 || !(p.revents&POLLIN)) {
            bytes[used]=0;
            fprintf(stderr,"[pty] slave text so far (%d): %s\n",used,bytes);
            check(0,marker);
        }
        int n=read(m,bytes+used,sizeof(bytes)-1-used);
        check(n>0,"slave output");
        used+=n; bytes[used]=0;
        if (strstr(bytes,marker)) break;
        check(used+1<(int)sizeof(bytes),"bounded capture");
    }
}

static volatile sig_atomic_t changed;

static void resize(int signo)
{
    changed=signo;
}

static void foreground(int signo)
{
    int s,m=pair(&s),status;
    pid_t child=fork();
    check(child>=0,"fork signal test");
    if (!child) {
        struct sigaction a={.sa_handler=resize};
        struct winsize got;
        struct timespec bound={3,0};
        char input[8];
        fd_set fds;
        close(m);
        if (setsid()<0 || ioctl(s,TIOCSCTTY,0)<0 || tcsetpgrp(s,getpgrp())<0 ||
            signal(signo,SIG_DFL)==SIG_ERR || sigaction(SIGWINCH,&a,NULL)<0) _exit(116);
        if (write(s,"armed\n",6)!=6) _exit(117);
        FD_ZERO(&fds);
        FD_SET(s,&fds);
        if (!changed) (void)pselect(s+1,&fds,NULL,NULL,&bound,NULL);
        if (changed!=SIGWINCH || ioctl(s,TIOCGWINSZ,&got) || got.ws_col!=72 ||
            write(s,"resized\n",8)!=8) _exit(118);
        FD_ZERO(&fds);
        FD_SET(s,&fds);
        if (pselect(s+1,&fds,NULL,NULL,&bound,NULL)!=1 || !FD_ISSET(s,&fds) ||
            read(s,input,sizeof(input))!=3 || memcmp(input,"go\n",3)) _exit(119);
        if (write(s,"sleep\n",6)!=6) _exit(120);
        (void)read(s,input,sizeof(input));
        _exit(121);
    }
    close(s);
    await_text(m,"armed");
    struct winsize w={20,72,504,320};
    check(ioctl(m,TIOCSWINSZ,&w)==0,"notify resize");
    await_text(m,"resized");
    check(write(m,"go\r",3)==3,"wake pselect");
    await_text(m,"sleep");
    usleep(30000);
    if (signo==SIGHUP) check(!close(m),"master hangup");
    else check(write(m,"\003",1)==1,"VINTR");
    check(waitpid(child,&status,0)==child && WIFSIGNALED(status) && WTERMSIG(status)==signo,
          "foreground signal delivered");
    if (signo!=SIGHUP) close(m);
    printf("[pty] SIGWINCH pselect blocking-read foreground signal=%d PASS\n",signo);
}

static void bash_session(void)
{
    int s,m=pair(&s);
    int status;
    pid_t child=fork();
    check(child>=0,"fork shell");
    if (!child) {
        if (setsid()<0 || ioctl(s,TIOCSCTTY,0)<0 || tcsetpgrp(s,getpgrp())<0 ||
            tcgetpgrp(s)!=getpgrp() || tcgetsid(s)!=getsid(0)) _exit(112);
        close(m);
        int tty=open("/dev/tty",O_RDWR|O_NOCTTY);
        if (tty<0 || tcgetsid(tty)!=getsid(0)) _exit(113);
        close(tty);
        for (int fd=0;fd<3;fd++) if (dup2(s,fd)!=fd) _exit(114);
        close(s);
        setenv("PS1","PTY> ",1);
        setenv("TERM","vt100",1);
        setenv("HISTFILE","/dev/null",1);
        execl("/bin/bash","bash","--noprofile","--norc","-i",(char *)0);
        _exit(115);
    }
    close(s);
    await_text(m,"PTY> ");
    check(tcgetpgrp(m)==child && tcgetsid(m)==child,"new foreground shell");
    static const char command[]="printf 'XNU-%s:%d\\n' \"$BASH_VERSION\" \"$((6*7))\"\r";
    check(write(m,command,sizeof(command)-1)==sizeof(command)-1,"shell input");
    await_text(m,"XNU-5.3.5(1)-release:42");
    check(write(m,"exit 7\r",7)==7,"exit input");
    check(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==7,"shell reaped");
    close(m);
    printf("[pty] interactive GNU Bash 5.3.5 pid=%d sid=pgid=child arithmetic=42 exit=7 PASS\n",child);
}

int main(int argc,char **argv)
{
    setbuf(stdout,NULL);
    if (argc==2 && !strcmp(argv[1],"--off")) {
        devices(0);
        check(open("/dev/ptmx",O_RDONLY)==-1 && errno==ENOENT &&
              open("/dev/pts/0",O_RDONLY)==-1 && errno==ENOENT &&
              open("/dev/ptmx",O_RDWR|O_NOCTTY)==-1 && errno==EACCES &&
              open("/dev/pts/0",O_RDWR|O_NOCTTY)==-1 && errno==EACCES &&
              isatty(0),"off by default");
        puts("[pty] disabled ENOENT console preserved PASS");
        return 0;
    }
    devices(1);
    discipline();
    typeahead();
    timeouts();
    foreground(SIGINT);
    foreground(SIGHUP);
    bash_session();
    discipline();
    puts("[pty] reopened fresh pair, returned to UART PASS");
    return 0;
}
