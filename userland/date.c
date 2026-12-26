/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Read-only UTC date. A separate image keeps strftime out of every applet.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <string.h>
#include <time.h>

int main(int argc, char **argv)
{
    int arg = 1;
    const char *format = "%a %b %e %H:%M:%S UTC %Y";
    char value[1024];
    struct tm utc;
    struct timespec now;

    if (arg<argc && !strcmp(argv[arg],"-u")) ++arg;
    if (arg<argc && argv[arg][0]=='+') format = argv[arg++]+1;
    if (arg!=argc) {
        fputs("usage: date [-u] [+format]\n",stderr);
        return 2;
    }
    if (clock_gettime(CLOCK_REALTIME,&now) || !gmtime_r(&now.tv_sec,&utc)) {
        perror("date");
        return 1;
    }
    if (!*format) value[0] = 0;
    else if (!strftime(value,sizeof(value),format,&utc)) {
        fputs("date: invalid or oversized format\n",stderr);
        return 1;
    }
    return puts(value)==EOF || fflush(stdout)==EOF;
}
