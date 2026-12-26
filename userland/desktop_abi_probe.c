/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Test the underlying guest ABI without shell path normalization.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysinfo.h>
#include <unistd.h>

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "[tools-abi] FAIL line=%d errno=%d: %s\n", __LINE__, errno, #test); \
    exit(1); } } while (0)

static void paths(void)
{
    char buf[160];
    struct stat info;
    CHECK(!chdir("//usr/lib/./../lib//"));
    CHECK(getcwd(buf, sizeof(buf)) && !strcmp(buf, "/usr/lib"));
    CHECK(!stat("./caribe.note", &info) && S_ISREG(info.st_mode));
    int dir = open("..", O_RDONLY | O_DIRECTORY);
    CHECK(dir >= 0 && !chdir("../../../.."));
    CHECK(getcwd(buf, sizeof(buf)) && !strcmp(buf, "/"));
    CHECK(!stat("/./../", &info) && S_ISDIR(info.st_mode));
    CHECK(!stat("usr//lib/../bin/", &info) && S_ISDIR(info.st_mode));
    CHECK(!stat("/proc/self/../caribe/./resources", &info));
    int fd = openat(dir, "lib/../lib/./caribe.note", O_RDONLY);
    CHECK(fd >= 0 && read(fd, buf, 14) == 14 && !memcmp(buf, "initrd-walker=", 14));
    CHECK(openat(fd, "etc/os-release", O_RDONLY) < 0 && errno == ENOTDIR);
    CHECK(openat(-1, "etc/os-release", O_RDONLY) < 0 && errno == EBADF);
    int absolute = openat(-1, "/etc/os-release", O_RDONLY);
    CHECK(absolute >= 0 && !close(absolute));
    CHECK(!close(fd) && !close(dir));
    CHECK(stat("/usr/missing/../lib", &info) < 0 && errno == ENOENT);
    CHECK(stat("/etc/os-release/..", &info) < 0 && errno == ENOTDIR);
    CHECK(stat("/etc/os-release/", &info) < 0 && errno == ENOTDIR);
    CHECK(!chdir("/usr/lib"));
    memset(buf, 'x', 125);
    buf[125] = 0;
    CHECK(open(buf, O_RDONLY) < 0 && errno == ENAMETOOLONG);
    CHECK(!chdir("/"));
    CHECK(!ttyname_r(0, buf, sizeof(buf)) && !strcmp(buf, "/dev/console"));
    CHECK(!stat(buf, &info) && S_ISCHR(info.st_mode));
    puts("[tools-abi] cwd openat stat root dot parent long-path console PASS");
}

static unsigned field(const char *file, const char *key)
{
    char buf[2048];
    int fd = open(file, O_RDONLY);
    CHECK(fd >= 0);
    ssize_t n = read(fd, buf, sizeof(buf)-1);
    CHECK(n > 0 && !close(fd));
    buf[n] = 0;
    char *p = strstr(buf, key), *end;
    CHECK(p);
    p += strlen(key);
    unsigned long result = strtoul(p, &end, 10);
    CHECK(end != p);
    return result;
}

static unsigned snapshot(void)
{
    struct sysinfo si;
    const char *resources = "/proc/caribe/resources";
    unsigned pages = field(resources, " free_pages=");
    unsigned live = field(resources, " process_live=");
    unsigned used = field(resources, " user_pages=");
    CHECK(!sysinfo(&si));
    CHECK(si.totalram == 256U*1024*1024 && si.mem_unit == 1);
    CHECK(si.freeram == pages*4096U && si.freeram > 0 && si.freeram < si.totalram);
    CHECK(si.procs == live && live == 3);
    CHECK(field("/proc/meminfo", "MemTotal:") == si.totalram/1024);
    CHECK(field("/proc/meminfo", "MemFree:") == pages*4);
    CHECK(field("/proc/meminfo", "MemAvailable:") == pages*4);
    printf("[tools-abi] vm pages=%u private=%u live=%u\n", pages, used, live);
    return used;
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    paths();
    unsigned base = snapshot();
    const unsigned bytes = 32U*4096;
    unsigned char *p = mmap(NULL, bytes, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
    CHECK(p != MAP_FAILED);
    memset(p, 0x37, bytes);
    CHECK(snapshot() == base+32);
    CHECK(!munmap(p, bytes) && snapshot() == base);
    puts("[tools-abi] sysinfo meminfo private pages +32 -32 PASS");
    return 0;
}
