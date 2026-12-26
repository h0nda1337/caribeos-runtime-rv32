/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#include <stdlib.h>
#include <unistd.h>

/* Each image requires > 1/8 of the shared frame pool, yet its file
 * stays small. Every holder checks BSS on entry and again after overlap. */
static volatile unsigned char backing[500*4096] __attribute__((aligned(4096)));

int main(int argc,char **argv)
{
    if(argc!=3) return 10;
    char byte;
    unsigned pid=(unsigned)getpid();
    for(unsigned i=0;i<500;i++) {
        if(backing[i*4096] || backing[i*4096+4095]) return 11;
        backing[i*4096]=(unsigned char)(pid+i);
        backing[i*4096+4095]=(unsigned char)~(pid+i);
    }
    if(write(atoi(argv[2]),"+",1)!=1 || read(atoi(argv[1]),&byte,1)!=0) return 12;
    for(unsigned i=0;i<500;i++)
        if(backing[i*4096]!=(unsigned char)(pid+i) ||
           backing[i*4096+4095]!=(unsigned char)~(pid+i)) return 13;
    return 0;
}
