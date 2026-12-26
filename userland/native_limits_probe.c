/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Run in isolation: another GUI would change the system-wide counts.
 */
#define _GNU_SOURCE
#include <atheos/areas.h>
#include <atheos/msgport.h>
#include <atheos/semaphore.h>
#include <uapi/caribe_area.h>
#include <uapi/caribe_ipc.h>
#include <uapi/caribe_sync.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "[limits] FAIL line=%d errno=%d: %s\n", __LINE__, errno, #test); \
    exit(1); } } while (0)
#define EXACT (AREA_READ | AREA_WRITE | AREA_EXACT_ADDRESS)
#define ROUNDS 10000U
static int control;
static unsigned ports, semaphores, objects, views;

static struct caribe_ipc_request ipc(void)
{
    struct caribe_ipc_request arg = {.abi=CARIBE_IPC_ABI, .operation=CARIBE_IPC_STATS};
    CHECK(!ioctl(control, CARIBE_IPC_CALL, &arg));
    return arg;
}
static struct caribe_sync_request sync_counts(void)
{
    struct caribe_sync_request arg = {.abi=CARIBE_SYNC_ABI, .operation=CARIBE_SYNC_STATS};
    CHECK(!ioctl(control, CARIBE_SYNC_CALL, &arg));
    return arg;
}
static struct caribe_area_request areas(void)
{
    struct caribe_area_request arg = {.abi=CARIBE_AREA_ABI, .operation=CARIBE_AREA_STATS};
    CHECK(!ioctl(control, CARIBE_AREA_CALL, &arg));
    return arg;
}
static void empty(void)
{
    struct caribe_ipc_request i = ipc();
    struct caribe_sync_request s = sync_counts();
    struct caribe_area_request a = areas();
    CHECK(i.queued == ports && s.units == semaphores && a.id == objects && a.source == views);
    CHECK(!i.ports && !i.messages && !s.live && !a.objects && !a.views && !a.pages);
    CHECK(a.allocations == a.frees);
}
static void join(pid_t pid)
{
    int status;
    CHECK(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status));
}
static void put(port_id id, unsigned code)
{
    CHECK(!send_msg_x(id, code, 0, 0, 0));
}
static void take(port_id id, unsigned expected)
{
    uint32_t code;
    CHECK(!get_msg_x(id, &code, 0, 0, 0) && code == expected);
}
static void *address(unsigned index)
{
    return (void *)(uintptr_t)(CARIBE_AREA_BASE + index * 4096U);
}

static void saturate(int abandon)
{
    port_id p[CARIBE_IPC_DESKTOP_PORTS];
    sem_id s[CARIBE_SYNC_DESKTOP_OBJECTS];
    area_id a[CARIBE_AREA_DESKTOP_VIEWS];
    unsigned n;
    void *ptr;
    for (n = 0; n < ports; ++n) {
        p[n] = create_port("full", 1);
        CHECK(p[n] > 0);
    }
    CHECK(create_port("overflow", 1) == -1 && errno == ENOSPC);
    CHECK(ipc().ports == ports);
    port_id last = p[ports-1];
    CHECK(!delete_port(last));
    p[ports-1] = create_port("high-slot", 1);
    CHECK(p[ports-1] > 0 && p[ports-1] != last);
    CHECK(send_msg_x(last, 1, 0, 0, 0) == -1 && errno == ENOENT);
    CHECK(!make_port_public(p[ports-1]) && find_port("high-slot") == p[ports-1]);
    for (n = 0; n < ports; ++n) put(p[n], n);
    CHECK(ipc().messages == ports);
    for (n = 0; n < semaphores; ++n) {
        s[n] = create_semaphore("full", 1, 0);
        CHECK(s[n] > 0 && !lock_semaphore(s[n]));
    }
    CHECK(create_semaphore("overflow", 1, 0) == -1 && errno == ENOSPC);
    CHECK(sync_counts().live == semaphores);
    sem_id old = s[semaphores-1];
    CHECK(!delete_semaphore(old));
    s[semaphores-1] = create_semaphore("high-slot", 0, 0);
    CHECK(s[semaphores-1] > 0 && s[semaphores-1] != old);
    CHECK(unlock_semaphore(old) == -1 && errno == EINVAL);
    for (n = 0; n < semaphores; ++n)
        CHECK(!unlock_semaphore(s[n]) && get_semaphore_count(s[n]) == 1);

    /* Use exact 4 KiB intervals. First-fit reserves 2 MiB between addresses;
     * exhaustion of that placement policy is not a view-table test. */
    for (n = 0; n < objects; ++n) {
        ptr = address(n);
        a[n] = create_area("page", &ptr, 4096, EXACT, 0);
        CHECK(a[n] > 0 && ptr == address(n) && !*(volatile unsigned *)ptr);
        *(volatile unsigned *)ptr = n + 1;
    }
    ptr = address(objects);
    CHECK(create_area("overflow", &ptr, 4096, EXACT, 0) == -1 && errno == ENOSPC);
    for (n = objects; n < views; ++n) {
        ptr = address(n);
        a[n] = clone_area("alias", &ptr, EXACT, 0, a[n-objects]);
        CHECK(a[n] > 0 && ptr == address(n) && *(volatile unsigned *)ptr == n-objects+1);
    }
    ptr = address(views);
    CHECK(clone_area("overflow", &ptr, EXACT, 0, a[0]) == -1 && errno == ENOSPC);
    area_id stale = a[views-1];
    CHECK(!delete_area(stale));
    ptr = address(views-1);
    a[views-1] = clone_area("high-slot", &ptr, EXACT, 0, a[objects-1]);
    CHECK(a[views-1] > 0 && a[views-1] != stale);
    CHECK(delete_area(stale) == -1 && errno == ENOENT);
    struct caribe_area_request usage = areas();
    CHECK(usage.objects == objects && usage.views == views && usage.pages == objects);
    if (abandon) _exit(0);

    for (n = 0; n < objects; ++n) CHECK(!delete_area(a[n]));
    CHECK(areas().pages == objects);
    for (n = objects; n < views; ++n) {
        CHECK(*(volatile unsigned *)address(n) == n-objects+1);
        CHECK(!delete_area(a[n]));
    }
    for (n = 0; n < semaphores; ++n) CHECK(!delete_semaphore(s[n]));
    for (n = 0; n < ports; ++n) {
        take(p[n], n);
        CHECK(!delete_port(p[n]));
    }
}

/* Prove that the worker went through XNU thread_block, not just fork().
 * The reader does not issue a blocking IPC operation during this interval. */
static pid_t blocked_writer(port_id target, unsigned code, int removed)
{
    unsigned before = ipc().limit;
    pid_t child = fork();
    CHECK(child >= 0);
    if (!child) {
        int rc = send_msg_x(target, code, 0, 0, 5000000);
        int ok = removed ? rc == -1 && errno == ENOENT : !rc;
        _exit(ok ? 0 : 3);
    }
    for (unsigned i = 0; i < 2000 && ipc().limit == before; ++i)
        CHECK(!usleep(1000));
    CHECK(ipc().limit == before+1 && !waitpid(child, 0, WNOHANG));
    return child;
}
static void pressure(void)
{
    port_id local = create_port("local", 1);
    port_id remote = create_port("other", 1);
    CHECK(local > 0 && remote > 0);
    CHECK(!make_port_public(local));
    struct caribe_ipc_request start = ipc();
    put(local, 1);
    put(remote, 2);
    pid_t first = blocked_writer(local, 3, 0);
    take(remote, 2);
    CHECK(ipc().size == start.size && !waitpid(first, 0, WNOHANG));
    take(local, 1);
    join(first);
    CHECK(ipc().size == start.size+1);
    take(local, 3);

    for (unsigned pass = 0; pass < 2; ++pass) {
        port_id a = create_port("pool-a", 32);
        port_id b = create_port("pool-b", 32);
        port_id none = create_port("empty", 1);
        CHECK(a > 0 && b > 0 && none > 0 && !make_port_public(a));
        for (unsigned n = 0; n < 32; ++n) { put(a, n); put(b, 32+n); }
        CHECK(ipc().messages == 64 && send_msg_x(local, 5, 0, 0, 0) == -1 && errno == EAGAIN);
        unsigned signals = ipc().size;
        pid_t queued = blocked_writer(a, 66, 1);
        pid_t shared = blocked_writer(local, 67, 0);
        CHECK(!delete_port(none) && ipc().size == signals);
        if (pass) CHECK(!delete_port(b));
        else take(b, 32);
        join(shared);
        CHECK(ipc().size == signals+1 && !waitpid(queued, 0, WNOHANG));
        take(local, 67);
        CHECK(ipc().size == signals+1);
        CHECK(!delete_port(a));
        join(queued);
        if (!pass) CHECK(!delete_port(b));
        CHECK(!ipc().messages);
    }
    struct caribe_ipc_request finish = ipc();
    CHECK(finish.limit-start.limit == 5 && finish.flags-start.flags == 5);
    CHECK(finish.size-start.size == 3 && finish.code == start.code);
    printf("[limits] writers blocked=5 resumed=5 directed=3 deleted=2 timeout=0 PASS\n");

    /* A timeout may leave one conservative interest hint, never a series. */
    put(local, 7);
    CHECK(send_msg_x(local, 8, 0, 0, 20000) == -1 && errno == ETIMEDOUT);
    take(local, 7);
    start = ipc();
    CHECK(start.code > finish.code && start.size-finish.size <= 1);
    for (unsigned n = 0; n < ROUNDS; ++n) {
        put(local, n);
        take(local, n);
    }
    finish = ipc();
    CHECK(finish.sends-start.sends == ROUNDS && finish.receives-start.receives == ROUNDS);
    CHECK(finish.limit == start.limit && finish.size == start.size);
    CHECK(!delete_port(local) && !delete_port(remote));
    printf("[limits] no-pressure transfers=%u writer-signals=0 PASS\n", ROUNDS);
}

int main(int argc, char **argv)
{
    int expanded = argc == 2 && !strcmp(argv[1], "--desktop");
    CHECK(argc == 1 || expanded);
    ports = expanded ? CARIBE_IPC_DESKTOP_PORTS : CARIBE_IPC_MAX_PORTS;
    semaphores = expanded ? CARIBE_SYNC_DESKTOP_OBJECTS : CARIBE_SYNC_MAX_OBJECTS;
    objects = expanded ? CARIBE_AREA_DESKTOP_OBJECTS : CARIBE_AREA_MAX_OBJECTS;
    views = expanded ? CARIBE_AREA_DESKTOP_VIEWS : CARIBE_AREA_MAX_VIEWS;
    CHECK(views == objects*2 && ports <= CARIBE_IPC_MAX_MESSAGES);
    control = open("/dev/caribe-ipc", O_RDWR | O_CLOEXEC);
    CHECK(control >= 0);
    empty();
    pid_t child = fork();
    CHECK(child >= 0);
    if (!child) saturate(1);
    join(child);
    empty();
    saturate(0);
    empty();
    printf("[limits] ports=%u sync=%u objects=%u views=%u stale=3 exit+release PASS\n",
           ports, semaphores, objects, views);
    pressure();
    empty();
    CHECK(!close(control));
    puts("[limits] tables empty and pages balanced PASS");
    return 0;
}
