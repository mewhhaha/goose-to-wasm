#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double ms(void) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC, &t));
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static long faults(void) {
    struct rusage usage;
    assert(!getrusage(RUSAGE_SELF, &usage));
    return usage.ru_minflt;
}

int main(void) {
    const size_t page = (size_t)sysconf(_SC_PAGESIZE), bytes = 64 * 1024 * 1024;
    for (int round = 0; round < 8; ++round) {
        for (int index = 0; index < 3; ++index) {
            int arm = (round + index) % 3;
            volatile unsigned char *p = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            assert(p != MAP_FAILED && !madvise((void *)p, bytes, MADV_NOHUGEPAGE));
            for (size_t i = 0; i < bytes; i += page) p[i] = 2;
            pid_t child = fork();
            assert(child >= 0);
            if (!child) _exit(0);
            assert(waitpid(child, NULL, 0) == child);
            long before = faults();
            double start = ms();
            if (arm == 1) {
                assert(!mprotect((void *)p, bytes, PROT_READ));
                assert(!mprotect((void *)p, bytes, PROT_READ | PROT_WRITE));
            }
            if (arm == 2) assert(!madvise((void *)p, bytes, MADV_POPULATE_WRITE));
            double kernel = ms() - start;
            long at_write = faults();
            start = ms();
            for (size_t i = 0; i < bytes; i += page) p[i] += 1;
            double write = ms() - start;
            printf("%d %d %.5f %.5f %ld %ld\n", round, arm, kernel, write, at_write - before, faults() - at_write);
            assert(!munmap((void *)p, bytes));
        }
    }
}
