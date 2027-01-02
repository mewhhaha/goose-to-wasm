/* What gosling needs from the system when it is built as a native program:
   copies of the process that share the tables. wtime has the same functions for
   Wasm. Where there is no fork, one process does everything. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { void *data; int64_t len; } GoslingSlice;
#ifdef _WIN32
#include <wchar.h>
#include <windows.h>
int64_t wt_fork(void) { return -1; }
int64_t wt_fork_wait(int64_t child) { (void)child; return -1; }
int64_t wt_fork_poll(int64_t milliseconds) { (void)milliseconds; return -1; }
int32_t wt_memory_share(void *at, int64_t count, int64_t size) { (void)at; (void)count; (void)size; return 0; }
#else
#include <limits.h>
#include <poll.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <signal.h>
#include <sys/prctl.h>
#endif
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif
#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
/* A copy must not go on when the process that it works for is gone. */
static pid_t starter = 0;
static void with_starter(void) { if (starter != 0 && getppid() != starter) _exit(1); }
int64_t wt_fork(void) {
    fflush(NULL); pid_t self = getpid(), child = fork();
    if (child == 0) {
        starter = self;
#ifdef __linux__
        prctl(PR_SET_PDEATHSIG, SIGKILL);
#endif
        with_starter();
    }
    return child;
}
int64_t wt_fork_wait(int64_t child) {
    int status; if (waitpid((pid_t)child, &status, 0) < 0) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
/* A child that has ended, without taking note of it; 0 if there is none in time. */
int64_t wt_fork_poll(int64_t milliseconds) {
    for (;;) {
        with_starter();
        siginfo_t info; info.si_pid = 0;
        if (waitid(P_ALL, 0, &info, WEXITED | WNOWAIT | WNOHANG) < 0) return -1;
        if (info.si_pid != 0) return info.si_pid;
        if (milliseconds == 0) return 0;
        poll(NULL, 0, 1); if (milliseconds > 0) milliseconds--;
    }
}
/* Only whole pages: the tables have unused room on both sides. */
int32_t wt_memory_share(void *at, int64_t count, int64_t size) {
    uintptr_t page = (uintptr_t)sysconf(_SC_PAGESIZE), from = ((uintptr_t)at + page - 1) & ~(page - 1), to = ((uintptr_t)at + (uintptr_t)(count * size)) & ~(page - 1);
    return mmap((void *)from, to - from, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS | MAP_FIXED | MAP_NORESERVE, -1, 0) != MAP_FAILED;
}
#endif
/* What is read or written before it stays before what is read or written after. */
void wt_fence(void) { __atomic_thread_fence(__ATOMIC_ACQ_REL); }
int64_t wt_word_cas(GoslingSlice word, int64_t old, int64_t next) {
    int32_t found = (int32_t)old; wt_fence();
    __atomic_compare_exchange_n((int32_t *)word.data, &found, (int32_t)next, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    return found;
}
#ifdef GOSLING_INSIDE
#ifdef __linux__
#include <fcntl.h>
int gosling_main(int argc, char **argv);
/* goosew asks for huge pages, which take longer to clear than a small program
   takes to compile, and make nothing here faster. */
static int gosling_run(int argc, char **argv) { prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0); return gosling_main(argc, argv); }
/* goosew starts programs with system. Checks of which programs a build runs know
   goosew but no shell, so its call of gosling goes without one, in
   a copy of the process, which saves loading it again: words in single
   quotes as driver_quote writes them, and 1>&2 2>/dev/null at the end. */
int __real_system(const char *command);
int __wrap_system(const char *command) {
    const char *own = getenv("GOOSEW_GOSLING"); size_t length = own ? strlen(own) : 0;
    if (length == 0 || strncmp(command + 1, own, length) != 0 || strncmp(command + 1 + length, "' --gosling ", 12) != 0) return __real_system(command);
    char *text = malloc(strlen(command) + 1), *to = text, *words[64]; int count = 0, quiet = 0, status;
    if (text == NULL) return -1;
    while (*command) {
        int quoted = 0; char *word = to;
        for (; *command && (quoted || *command != ' '); command++) {
            if (*command == '\'') quoted = !quoted;
            else { if (*command == '\\' && !quoted) command++; *to++ = *command; }
        }
        *to++ = 0; while (*command == ' ') command++;
        if (strcmp(word, "1>&2") == 0) continue; if (strcmp(word, "2>/dev/null") == 0) quiet = 1; else if (count < 63) words[count++] = word;
    }
    words[count] = NULL; fflush(NULL); pid_t child = fork();
    if (child == 0) {
        if (quiet) { int none = open("/dev/null", O_WRONLY); dup2(2, 1); if (none >= 0) dup2(none, 2); }
        words[1] = words[0]; exit(gosling_run(count - 1, words + 1));
    }
    if (child < 0 || waitpid(child, &status, 0) < 0) status = -1;
    free(text); return status;
}
#endif
/* Linked into goosew. `goosew --gosling ...` is gosling, and its own main never
   runs. Otherwise goosew is told by which name it can start gosling. */
#ifndef __linux__
int gosling_main(int argc, char **argv);
#define gosling_run gosling_main
#endif
#ifdef _WIN32
__attribute__((constructor)) static void gosling_enter(void) {
    int argc = __argc; char **argv = __argv; wchar_t path[32768];
    DWORD length = GetModuleFileNameW(NULL, path, 32768);
    if (length > 0 && length < 32768) _wputenv_s(L"GOOSEW_GOSLING", path);
#else
__attribute__((constructor)) static void gosling_enter(int argc, char **argv) {
#ifdef __APPLE__
    char given[PATH_MAX], path[PATH_MAX]; uint32_t size = sizeof given;
    if (_NSGetExecutablePath(given, &size) == 0 && realpath(given, path)) setenv("GOOSEW_GOSLING", path, 1);
#else
    char path[PATH_MAX]; if (realpath("/proc/self/exe", path)) setenv("GOOSEW_GOSLING", path, 1);
#endif
#endif
    if (argc > 1 && strcmp(argv[1], "--gosling") == 0) { argv[1] = argv[0]; exit(gosling_run(argc - 1, argv + 1)); }
}
#endif
