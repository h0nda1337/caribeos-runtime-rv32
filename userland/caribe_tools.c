/* Copyright (c) 2026 h0nda1337
 * SPDX-License-Identifier: BSD-2-Clause
 * Small read-only multicall tools for the graphical RV32 initrd.
 */
#define _POSIX_C_SOURCE 200809L
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static const char *program;
static int usage(const char *syntax)
{
    fprintf(stderr, "usage: %s %s\n", program, syntax);
    return 2;
}
static int error_at(const char *path)
{
    fprintf(stderr, "%s: %s: %s\n", program, path, strerror(errno));
    return 1;
}
static int number(const char *value, unsigned *out)
{
    char *end;
    if (!value || !isdigit((unsigned char)*value)) return -1;
    errno = 0;
    unsigned long n = strtoul(value, &end, 10);
    if (errno || *end || n > INT_MAX) return -1;
    *out = (unsigned)n;
    return 0;
}
static int write_all(const char *buffer, size_t size)
{
    while (size) {
        ssize_t n = write(STDOUT_FILENO, buffer, size);
        if (n == -1 && errno == EINTR) continue;
        if (n <= 0) return -1;
        size -= (size_t)n;
        buffer += n;
    }
    return 0;
}

typedef struct {
    unsigned long long lines, words, bytes;
} Counts;
enum { LINES=1, WORDS=2, BYTES=4 };

static void print_counts(Counts n, int flags, const char *path)
{
    int next = 0;
    if (flags & LINES) { printf("%llu", n.lines); next = 1; }
    if (flags & WORDS) { printf("%s%llu", next ? " " : "", n.words); next = 1; }
    if (flags & BYTES) printf("%s%llu", next ? " " : "", n.bytes);
    if (path) printf(" %s", path);
    putchar('\n');
}

static int stream(int fd, int count, int head, unsigned left, Counts *totals, const char *name)
{
    char buf[2048];
    int word = 0;
    Counts n = {0};
    while (!head || left) {
        /* A pipe or shared stdin cannot seek back past the last requested line. */
        ssize_t got = read(fd, buf, head && fd == STDIN_FILENO ? 1 : sizeof(buf));
        if (got == -1 && errno == EINTR) continue;
        if (got == -1) return error_at(name ? name : "stdin");
        if (!got) break;
        if (count) {
            n.bytes += got;
            for (ssize_t i = 0; i < got; ++i) {
                int next = !isspace((unsigned char)buf[i]);
                n.lines += buf[i] == '\n';
                n.words += !word && next;
                word = next;
            }
        } else {
            if (head) {
                for (ssize_t i = 0; i < got; ++i) {
                    if (buf[i] == '\n' && !--left) { got = i+1; break; }
                }
            }
            if (write_all(buf, (size_t)got)) return error_at("stdout");
        }
    }
    if (count) {
        print_counts(n, count, name);
        totals->lines += n.lines;
        totals->words += n.words;
        totals->bytes += n.bytes;
    }
    return 0;
}

static int streams(int argc, char **argv)
{
    int wc = !strcmp(program, "wc"), head = !strcmp(program, "head");
    int option, flags = 0, failed = 0;
    unsigned lines = 10;
    while ((option = getopt(argc, argv, wc ? "lwc" : head ? "n:" : "u")) != -1) {
        switch (option) {
        case 'l': flags |= LINES; break;
        case 'w': flags |= WORDS; break;
        case 'c': flags |= BYTES; break;
        case 'u': break;
        case 'n': if (number(optarg, &lines)) return usage("[-n lines] [file ...]"); break;
        default: return usage(wc ? "[-lwc] [file ...]" : head ? "[-n lines] [file ...]" : "[-u] [file ...]");
        }
    }
    if (wc && !flags) flags = LINES|WORDS|BYTES;
    Counts totals = {0};
    if (argc == optind) return stream(0, flags, head, lines, &totals, NULL);
    int many = argc > optind+1;
    for (int i = optind; i < argc; ++i) {
        int input = !strcmp(argv[i], "-");
        int fd = input ? STDIN_FILENO : open(argv[i], O_RDONLY);
        if (fd < 0) { failed |= error_at(argv[i]); continue; }
        if (head && many) {
            printf("%s==> %s <==\n", i > optind ? "\n" : "", input ? "standard input" : argv[i]);
            fflush(stdout);
        }
        failed |= stream(fd, flags, head, lines, &totals, argv[i]);
        if (!input && close(fd)) failed |= error_at(argv[i]);
    }
    if (wc && many) print_counts(totals, flags, "total");
    return failed;
}

static int visible(const struct dirent *entry)
{
    return entry->d_name[0] != '.';
}
static int compare_names(const struct dirent **a, const struct dirent **b)
{
    return strcmp((*a)->d_name, (*b)->d_name);
}
static void file_details(const struct stat *st)
{
    char mode[11] = "----------";
    if (S_ISDIR(st->st_mode)) mode[0]='d';
    else if (S_ISCHR(st->st_mode)) mode[0]='c';
    else if (S_ISBLK(st->st_mode)) mode[0]='b';
    else if (S_ISLNK(st->st_mode)) mode[0]='l';
    else if (S_ISFIFO(st->st_mode)) mode[0]='p';
    for (unsigned n = 0; n < 9; ++n)
        if (st->st_mode & (0400U >> n)) mode[1+n] = "rwx"[n%3];
    printf("%s %2ju %ju %ju %8jd ", mode, (uintmax_t)st->st_nlink,
           (uintmax_t)st->st_uid, (uintmax_t)st->st_gid, (intmax_t)st->st_size);
}
static const char *suffix(mode_t mode)
{
    if (S_ISDIR(mode)) return "/";
    if (S_ISLNK(mode)) return "@";
    if (S_ISREG(mode) && (mode & 0111)) return "*";
    if (S_ISFIFO(mode)) return "|";
    return "";
}
static int list(const char *path, int all, int detail, int label, int single, int titles)
{
    struct stat st;
    if (lstat(path, &st)) return error_at(path);
    if (!S_ISDIR(st.st_mode)) {
        if (detail) file_details(&st);
        printf("%s%s\n", path, label ? suffix(st.st_mode) : "");
        return 0;
    }
    struct dirent **entries;
    int count = scandir(path, &entries, all ? NULL : visible, compare_names);
    if (count < 0) return error_at(path);
    if (titles) printf("%s:\n", path);
    struct winsize window = {0};
    int width = 0, column = 0, failed = 0;
    if (!single && !detail && !ioctl(1, TIOCGWINSZ, &window)) width = window.ws_col;
    for (int i = 0; i < count; ++i) {
        char *name = entries[i]->d_name;
        const char *mark = "";
        if (detail || label) {
            char child[PATH_MAX];
            int length = snprintf(child, sizeof(child), "%s%s%s", path, path[strlen(path)-1]=='/' ? "" : "/", name);
            if (length < 0 || (size_t)length >= sizeof(child)) { errno = ENAMETOOLONG; failed |= error_at(name); }
            else if (lstat(child, &st)) failed |= error_at(child);
            else {
                if (detail) file_details(&st);
                if (label) mark = suffix(st.st_mode);
            }
        }
        int size = (int)(strlen(name) + strlen(mark));
        if (column && column+2+size >= width) { putchar('\n'); column = 0; }
        if (column) { fputs("  ", stdout); column += 2; }
        printf("%s%s", name, mark);
        column += size;
        if (!width) { putchar('\n'); column = 0; }
        free(entries[i]);
    }
    if (column) putchar('\n');
    free(entries);
    return failed;
}
static int ls(int argc, char **argv)
{
    int option, all=0, detail=0, label=0, single=0, failed=0;
    while ((option=getopt(argc,argv,"alF1")) != -1) {
        switch (option) {
        case 'a': all=1; break;
        case 'l': detail=1; break;
        case 'F': label=1; break;
        case '1': single=1; break;
        default: return usage("[-alF1] [path ...]");
        }
    }
    if (optind == argc) return list(".", all, detail, label, single, 0);
    for (int i = optind; i < argc; ++i) {
        if (i > optind) putchar('\n');
        failed |= list(argv[i], all, detail, label, single, argc > optind+1);
    }
    return failed;
}

static int system_name(int argc, char **argv)
{
    struct utsname u;
    if (uname(&u)) return error_at("uname");
    const char *opts = "snrvm";
    const char *fields[] = {u.sysname, u.nodename, u.release, u.version, u.machine};
    int option, next = 0;
    unsigned flags = 0;
    while ((option=getopt(argc,argv,"asnrvm")) != -1) {
        const char *p = strchr(opts, option);
        if (option == 'a') flags = 31;
        else if (p) flags |= 1U << (p-opts);
        else return usage("[-asnrvm]");
    }
    if (optind != argc) return usage("[-asnrvm]");
    if (!flags) flags = 1;
    for (int i=0; opts[i]; ++i) {
        if (!(flags & (1U<<i))) continue;
        printf("%s%s", next ? " " : "", fields[i]);
        next = 1;
    }
    putchar('\n');
    return 0;
}

static int run(int argc, char **argv)
{
    if (!strcmp(program, "ls")) return ls(argc, argv);
    if (!strcmp(program, "uname")) return system_name(argc, argv);
    if (!strcmp(program, "wc") || !strcmp(program, "head") || !strcmp(program, "cat"))
        return streams(argc, argv);
    if (!strcmp(program, "sleep")) {
        unsigned seconds;
        if (argc != 2 || number(argv[1], &seconds)) return usage("seconds");
        struct timespec left = {.tv_sec=seconds};
        while (nanosleep(&left, &left)) if (errno != EINTR) return error_at("nanosleep");
        return 0;
    }
    if (!strcmp(program, "printenv")) {
        int missing = 0;
        if (argc == 1) {
            extern char **environ;
            for (char **v = environ; *v; ++v) puts(*v);
        }
        for (int i=1; i<argc; ++i) {
            const char *v = getenv(argv[i]);
            if (v) puts(v);
            else missing = 1;
        }
        return missing;
    }
    if (argc != 1) return usage("");
    if (!strcmp(program, "clear")) { fputs("\033[2J\033[H", stdout); return 0; }
    if (!strcmp(program, "id")) {
        printf("uid=%ju gid=%ju\n", (uintmax_t)getuid(), (uintmax_t)getgid());
        return 0;
    }
    if (!strcmp(program, "tty")) {
        char *name = ttyname(STDIN_FILENO);
        puts(name ? name : "not a tty");
        return name ? 0 : 1;
    }
    return usage("unknown applet");
}

int main(int argc, char **argv)
{
    if (argc < 1) return 2;
    const char *base = strrchr(argv[0], '/');
    program = base ? base+1 : argv[0];
    int rc = run(argc, argv);
    if (fflush(stdout) || ferror(stdout)) return error_at("stdout");
    return rc;
}
