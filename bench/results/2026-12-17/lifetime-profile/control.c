// Confirm lifetime totals on the original release executable, using the same clock
// boundaries that compile_lab.py verifies against --wasm-stats.
#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <dlfcn.h>
#include <unistd.h>
#include <time.h>
#include "probe.h"
static int (*real_time)(clockid_t, struct timespec *);
static int owner, clocks;
__attribute__((constructor)) static void init(void) {
    real_time = dlsym(RTLD_NEXT, "clock_gettime");
    owner = gettid();
}
int clock_gettime(clockid_t id, struct timespec *out) {
    if (!real_time)
        real_time = dlsym(RTLD_NEXT, "clock_gettime");
    int rc = real_time(id, out);
    if (!rc && id == CLOCK_MONOTONIC && gettid() == owner) {
        static int inside;
        if (!inside) {
            inside = 1;
            clocks++;
            if (clocks == 3)
                lp_start();
            if (clocks == 4)
                lp_end();
            fprintf(stderr, "clock %lu\n", out->tv_sec * 1000000000UL + out->tv_nsec);
            inside = 0;
        }
    }
    return rc;
}
