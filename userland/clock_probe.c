/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Check independent clock paths inside an actual RV32-musl process.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include "include/uapi/caribe_thread.h"

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "[clock] FAIL line=%d errno=%d: %s\n", __LINE__, errno, #expr); \
    exit(1); } } while (0)

static int64_t stamp(clockid_t id)
{
    struct timespec ts;
    CHECK(clock_gettime(id,&ts)==0 && ts.tv_sec>=0 && ts.tv_nsec>=0 && ts.tv_nsec<1000000000);
    return (int64_t)ts.tv_sec*1000000000+ts.tv_nsec;
}

static int64_t proc_time(const char *name, const char *pattern)
{
    char line[256];
    int64_t value = -1;
    FILE *f = fopen(name,"r");
    CHECK(f);
    while (fgets(line,sizeof(line),f))
        if (sscanf(line,pattern,&value)==1) break;
    CHECK(!fclose(f) && value>=0);
    return value;
}

int main(void)
{
    _Static_assert(sizeof(time_t)==8 && sizeof(void *)==4,"RV32 time64 required");
    const int64_t second = 1000000000;
    int64_t m0 = stamp(CLOCK_MONOTONIC), r0 = stamp(CLOCK_REALTIME);
    struct timeval tv;
    CHECK(!gettimeofday(&tv,NULL) && tv.tv_usec>=0 && tv.tv_usec<1000000);
    CHECK(tv.tv_sec*second+tv.tv_usec*1000LL>=r0-999);
    int64_t coarse = stamp(CLOCK_REALTIME_COARSE);
    CHECK(coarse>=r0 && time(NULL)>=coarse/second);

    /* musl may translate legacy syscalls, so exercise the old ABI directly. */
    int32_t ts32[2]={-1,-1}, tv32[2]={-1,-1};
    int64_t ts64[2]={-1,-1};
    CHECK(!syscall(403,0,ts64) && ts64[1]>=0 && ts64[1]<second);
    CHECK(ts64[0]*second+ts64[1]>=coarse);
    int overflow = ts64[0]>INT32_MAX;
    if (overflow) {
        CHECK(syscall(113,0,ts32)==-1 && errno==EOVERFLOW);
        CHECK(syscall(169,tv32,0)==-1 && errno==EOVERFLOW);
        CHECK(ts32[0]==-1 && ts32[1]==-1 && tv32[0]==-1 && tv32[1]==-1);
    } else {
        CHECK(!syscall(113,0,ts32) && ts32[0]>=ts64[0] && ts32[1]>=0 && ts32[1]<second);
        CHECK(!syscall(169,tv32,0) && tv32[0]>=ts32[0] && tv32[1]>=0 && tv32[1]<1000000);
    }
    CHECK(syscall(403,0,0)==-1 && errno==EFAULT);

    int64_t boot = proc_time("/proc/stat","btime %" SCNd64);
    int64_t up = proc_time("/proc/uptime","%" SCNd64);
    struct caribe_thread_request req = {.abi=CARIBE_THREAD_ABI,.operation=CARIBE_THREAD_CLOCK};
    CHECK(!syscall(CARIBE_THREAD_ECALL,&req));
    int64_t mono = ((uint64_t)req.reserved[CARIBE_THREAD_TIME_HIGH]<<32) |
                   req.reserved[CARIBE_THREAD_TIME_LOW];
    int64_t utc = ((uint64_t)req.reserved[CARIBE_THREAD_UTC_HIGH]<<32) |
                  req.reserved[CARIBE_THREAD_UTC_LOW];
    CHECK(boot ? utc>=r0 && (utc-mono)/second==boot : utc==0);
    CHECK(syscall(CARIBE_THREAD_ECALL,&req)==-1 && errno==EINVAL);
    struct timespec delay={.tv_nsec=30000000};
    CHECK(!nanosleep(&delay,NULL));
    int64_t r1 = stamp(CLOCK_REALTIME), m1 = stamp(CLOCK_MONOTONIC);
    CHECK(r1>=ts64[0]*second+ts64[1] && r1>=tv.tv_sec*second+tv.tv_usec*1000LL);
    CHECK(mono>=m0 && mono<=m1 && utc<=r1);
    CHECK(r1-r0>=delay.tv_nsec && m1-m0>=r1-r0);
    CHECK(m0/second<=up && up<=m1/second && m1/second<600);
    CHECK((r1-m1)/second<=boot && boot<=(r0-m0)/second);
    printf("[clock] UTC=%" PRId64 " boot=%" PRId64 " mono=%" PRId64
           " elapsed_ns=%" PRId64 " time32=%s PASS\n",
           r1/second,boot,m1/second,r1-r0,overflow?"EOVERFLOW":"OK");
    return 0;
}
