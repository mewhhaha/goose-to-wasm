/* What gosling needs from the system when it is built as a native program:
   copies of the process that share the tables. wtime has the same functions for
   Wasm. Where there is no fork, one process does everything. */
#include <stdint.h>
#include <stdio.h>
typedef struct { void *data; int64_t len; } GoslingSlice;
#ifdef _WIN32
int64_t wt_fork(void) { return -1; }
int64_t wt_fork_wait(int64_t child) { (void)child; return -1; }
int64_t wt_fork_poll(int64_t milliseconds) { (void)milliseconds; return -1; }
int32_t wt_memory_share(void *at, int64_t count, int64_t size) { (void)at; (void)count; (void)size; return 0; }
#else
#include <poll.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
int64_t wt_fork(void) { fflush(NULL); return fork(); }
int64_t wt_fork_wait(int64_t child) {
    int status; if (waitpid((pid_t)child, &status, 0) < 0) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
/* A child that has ended, without taking note of it; 0 if there is none in time. */
int64_t wt_fork_poll(int64_t milliseconds) {
    for (;;) {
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
int64_t wt_word_cas(GoslingSlice word, int64_t old, int64_t next) {
    int32_t found = (int32_t)old;
    __atomic_compare_exchange_n((int32_t *)word.data, &found, (int32_t)next, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    return found;
}
