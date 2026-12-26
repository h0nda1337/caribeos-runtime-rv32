/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

#define SELF "/tests/exec-banks"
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

static int saturate(void)
{
    int gate[2], ready[2], held = 0, ok = 1;
    pid_t children[5];
    char reader[16], writer[16], byte;
    if (pipe(gate) || pipe(ready))
        return 0;
    snprintf(reader, sizeof reader, "%d", gate[0]);
    snprintf(writer, sizeof writer, "%d", ready[1]);
    while (held < 5) {
        /* PT_INTERP must not consume the last bank if a pair cannot fit. */
        if (held == 4) {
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
            execl(SELF, SELF, reader, writer, (char *)0);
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
    return ok;
}

int main(int argc, char **argv)
{
    if (argc == 3) {
        char byte;
        return write(atoi(argv[2]), "+", 1) != 1 ||
               read(atoi(argv[1]), &byte, 1) != 0;
    }
    if (argc != 1 || !saturate())
        return 1;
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
    if (!saturate())
        return 5;
    puts("[exec-banks] static=8 pair-atomic rollback=4 interp=4 refill=8 PASS");
    return 0;
}
