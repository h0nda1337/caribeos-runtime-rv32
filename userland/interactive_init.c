/*
 * Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 */

#define _GNU_SOURCE

#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;

static int
fail(const char *operation)
{
    printf("[process-gate-11] FAIL %s errno=%d\n", operation, errno);
    return 1;
}

#ifdef CARIBE_GRAPHICAL_INIT
#include <string.h>
#include <sys/stat.h>

/* The initrd is read-only. Do not interpret its contents as a command. */
static int
desktop_configured(void)
{
    static const char desktop[] = "session=syllable\nstartup=desktop\n";
    static const char console[] = "session=syllable\nstartup=console\n";
    char data[96];
    FILE *fp = fopen("/etc/caribe/session.conf", "r");
    if (!fp) return -1;
    size_t n = fread(data, 1, sizeof(data), fp);
    int error = ferror(fp);
    fclose(fp);
    if (error) return -1;
    if (n == sizeof(desktop)-1 && !memcmp(data, desktop, n)) return 1;
    if (n == sizeof(console)-1 && !memcmp(data, console, n)) return 0;
    return -1;
}

static int
start_desktop(void)
{
    int selected = desktop_configured();
    if (selected <= 0) {
        puts(selected ? "[startup] invalid configuration; using console" :
                        "[startup] configured console");
        return 0;
    }
    static const char *required[] = {
        "/bin/caribe-session", "/bin/SyllableSession", "/bin/appserver",
        "/bin/Desktop", "/bin/Dock", "/bin/Terminal", "/bin/DesktopPrefs"
    };
    for (unsigned i = 0; i < sizeof(required)/sizeof(*required); ++i) {
        struct stat st;
        if (stat(required[i], &st) || !S_ISREG(st.st_mode)) {
            printf("[startup] missing %s; using console\n", required[i]);
            return 0;
        }
    }
    /* Keep the same profile for a manual caribe-session after logout.
     * Only the graphical image with a valid desktop configuration gets it. */
    if (setenv("CARIBE_WALLPAPER", "1", 1) || setenv("CARIBE_COMPOSE", "1", 1) ||
        setenv("CARIBE_DOCK_SWITCHER", "1", 1) || setenv("CARIBE_DOCK_CLOCK", "1", 1)) {
        printf("[startup] cannot set desktop profile errno=%d; using console\n", errno);
        return 0;
    }
    puts("[startup] PID1 session=syllable startup=desktop");
    pid_t child = (pid_t)syscall(SYS_clone, SIGCHLD, 0, 0, 0, 0);
    if (child < 0) {
        printf("[startup] cannot start desktop errno=%d; using console\n", errno);
        return 0;
    }
    if (!child) {
        char *args[] = {(char *)"/bin/caribe-session", NULL};
        if (setpgid(0, 0) || tcsetpgrp(STDIN_FILENO, getpgrp()))
            _exit(126);
        execve(args[0], args, environ);
        _exit(127);
    }
    int status;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || tcsetpgrp(STDIN_FILENO, getpgrp()) ||
        tcgetpgrp(STDIN_FILENO) != getpgrp()) return -1;
    printf("[startup] PID1 reaped desktop pid=%ld status=%d signal=%d foreground=%ld\n",
           (long)child, WIFEXITED(status) ? WEXITSTATUS(status) : -1,
           WIFSIGNALED(status) ? WTERMSIG(status) : 0, (long)getpgrp());
    return 0;
}
#endif

int
main(void)
{
    char *bash_argv[] = {
        (char *)"/bin/bash",
        (char *)"--noprofile",
        (char *)"--norc",
        (char *)"-i",
        NULL
    };
    pid_t pid;
    pid_t waited;
    int status;

    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    if (getpid() != 1 || !isatty(STDIN_FILENO) ||
        !isatty(STDOUT_FILENO) || !isatty(STDERR_FILENO)) {
        return fail("PID1/TTY identity");
    }
    if (chdir("/") != 0 || setenv("HOME", "/", 1) != 0 ||
        setenv("PATH", "/sbin:/bin", 1) != 0 ||
        setenv("TERM", "vt100", 1) != 0 ||
        setenv("PS1", "bash-5.3$ ", 1) != 0 ||
        setenv("HISTFILE", "/dev/null", 1) != 0 ||
        setenv("LC_ALL", "C", 1) != 0) {
        return fail("interactive environment");
    }
    if (setpgid(0, 0) != 0 || tcsetpgrp(STDIN_FILENO, getpgrp()) != 0) {
        return fail("PID1 foreground process group");
    }

    printf("[process-gate-11] PID 1 interactive init started "
        "tty=1 pgid=%ld sid=%ld PASS\n", (long)getpgrp(),
        (long)getsid(0));
#ifdef CARIBE_GRAPHICAL_INIT
    if (start_desktop()) return fail("desktop wait or foreground reclaim");
    puts("[startup] PID1 console ready");
#endif
    printf("CaribeOS login shell\n");

    pid = (pid_t)syscall(SYS_clone, SIGCHLD, 0, 0, 0, 0);
    if (pid < 0) {
        return fail("clone Bash child");
    }
    if (pid == 0) {
        if (setpgid(0, 0) != 0 ||
            tcsetpgrp(STDIN_FILENO, getpgrp()) != 0) {
            _exit(126);
        }
        execve("/bin/bash", bash_argv, environ);
        printf("[process-gate-11] FAIL execve /bin/bash errno=%d\n", errno);
        _exit(127);
    }
	if (setpgid(pid, pid) != 0 || tcsetpgrp(STDIN_FILENO, pid) != 0) {
		return fail("Bash foreground process group handoff");
	}

    printf("[process-gate-11] Bash child pid=%ld affinity=cpu0 PASS\n",
        (long)pid);
    do {
        waited = waitpid(pid, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != pid) {
        return fail("waitpid Bash child");
    }
	if (tcsetpgrp(STDIN_FILENO, getpgrp()) != 0) {
		return fail("PID1 terminal foreground reclaim");
	}
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
        printf("[process-gate-11] FAIL Bash wait status=0x%x\n", status);
        return 1;
    }

#ifdef CARIBE_GRAPHICAL_INIT
    printf("[startup] Bash exited status=0 and PID1 reaped pid=%ld PASS\n", (long)pid);
#else
    printf("[process-gate-11] Bash exited status=0 and PID1 reaped PID2 PASS\n");
#endif
    printf("[process-gate-11] Gate 11 persistent interactive Bash PASS\n");
    return 0;
}
