/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define SELF "/tests/exec-banks"
#define LARGE "/tests/exec-frame"
#define INTERP "/bin/interp-probe"
#define MISSING "/bin/process-exec-badinterp"

/* The dedicated test runs under interactive-init + Bash. Together with this
 * program they occupy banks 1..3. Holders block in read, without polling. */
static int reap(pid_t pid)
{
    int state;
    return waitpid(pid, &state, 0) == pid && WIFEXITED(state) &&
           WEXITSTATUS(state) == 0;
}

enum { FIXED, IMAGES, LOANS };

static int resource(const char *name)
{
    char buffer[2048];
    int fd=open("/proc/caribe/resources",O_RDONLY);
    if(fd<0) return -1;
    int count=read(fd,buffer,sizeof(buffer)-1);
    close(fd);
    if(count<=0) return -1;
    buffer[count]=0;
    char *value=strstr(buffer,name);
    return value ? atoi(value+strlen(name)) : -1;
}

static int hold(int reader,int writer,int loans)
{
    const unsigned size=160*4096;
    unsigned char *data=NULL,tag=(unsigned char)getpid();
    char byte;
    if(loans) {
        data=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(data==MAP_FAILED) {
            (void)write(writer,"!",1);
            return 6;
        }
        for(unsigned i=0;i<size;i+=4096) {
            if(data[i]) {
                (void)write(writer,"!",1);
                return 7;
            }
            data[i]=tag;
        }
    }
    if(write(writer,"+",1)!=1 || read(reader,&byte,1)!=0) return 8;
    if(data) {
        for(unsigned i=0;i<size;i+=4096) if(data[i]!=tag) return 9;
        if(munmap(data,size)) return 10;
    }
    return 0;
}

static int saturate(int mode, int desktop)
{
    int gate[2], ready[2], held = 0, ok = 1;
    int holders = mode==FIXED ? 5 : desktop ? 13 : 9;
    int large = desktop ? 6 : 7;
    pid_t children[13];
    char reader[16], writer[16], byte;
    if (pipe(gate) || pipe(ready))
        return 0;
    snprintf(reader, sizeof reader, "%d", gate[0]);
    snprintf(writer, sizeof writer, "%d", ready[1]);
    while (held < holders) {
        if (mode==IMAGES && held == (desktop ? 12 : 7)) {
            /* At least one slot, but fewer than 500 free image frames. */
            int available = resource(" image_free=");
            if (available < 0 || available >= 500) {
                fprintf(stderr, "unexpected image capacity: %d\n", available);
                ok = 0;
                break;
            }
            execl(LARGE, LARGE, "unexpected", (char *)0);
            if (errno != EAGAIN) {
                ok = 0;
                break;
            }
        }
        /* PT_INTERP must not consume the last bank if a pair cannot fit. */
        if (held == holders - 1) {
            execl(INTERP, INTERP, (char *)0);
            if (errno != EAGAIN) {
                ok = 0;
                break;
            }
        }
        pid_t child = fork();
        if (!child) {
            close(gate[1]);
            close(ready[0]);
            const char *image = mode==IMAGES && held < large ? LARGE : SELF;
            execl(image, image, reader, writer, mode==LOANS ? "loans" : NULL, (char *)0);
            (void)write(ready[1], "!", 1);
            _exit(1);
        }
        if (child < 0) {
            ok = 0;
            break;
        }
        children[held++] = child;
        if (read(ready[0], &byte, 1) != 1 || byte != '+') {
            ok = 0;
            break;
        }
    }
    if (ok && mode==LOANS) {
        int loans=resource(" image_loans=");
        if(loans<holders*160-1024 || resource(" exec_arenas=")!=holders+3) ok=0;
        else printf("[exec-banks] mmap private=%dx160 loans=%d\n",holders,loans);
    }
    if (ok) {
        execl(SELF, SELF, "unexpected", (char *)0);
        ok = errno == EAGAIN;
    }
    close(ready[0]);
    close(ready[1]);
    close(gate[0]);
    close(gate[1]);
    while (held)
        if (!reap(children[--held]))
            ok = 0;
    return ok && (mode==FIXED || resource(" image_loans=")==0);
}

int main(int argc, char **argv)
{
    if (argc == 3 || (argc == 4 && !strcmp(argv[3],"loans")))
        return hold(atoi(argv[1]),atoi(argv[2]),argc==4);
    int desktop = argc == 2 && !strcmp(argv[1], "--desktop");
    int pooled = desktop || (argc == 2 && !strcmp(argv[1], "--pool"));
    if ((!pooled && argc != 1) || !saturate(pooled ? IMAGES : FIXED,desktop))
        return 1;
    if (pooled && !saturate(LOANS,desktop)) return 6;
    for (int i = 0; i < 4; ++i) {
        pid_t child = fork();
        if (!child) {
            execl(MISSING, MISSING, (char *)0);
            if (errno != ENOENT)
                _exit(2);
            execl(INTERP, INTERP, (char *)0);
            _exit(3);
        }
        if (child < 0 || !reap(child))
            return 4;
    }
    if (!saturate(pooled ? IMAGES : FIXED,desktop))
        return 5;
    puts(desktop ? "[exec-banks] pooled=16 private=6x500 zero-fill frames-full pair-atomic rollback=4 interp=4 refill=16 PASS"
       : pooled ? "[exec-banks] pooled=12 private=7x500 zero-fill frames-full pair-atomic rollback=4 interp=4 refill=12 PASS"
                : "[exec-banks] static=8 pair-atomic rollback=4 interp=4 refill=8 PASS");
    return 0;
}
