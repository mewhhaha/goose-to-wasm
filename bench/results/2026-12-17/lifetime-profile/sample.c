// Collect user-mode instruction or cycle samples on the main compiler thread.
// Match timestamps to phase boundaries after the process exits.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <linux/perf_event.h>
#include <stdint.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
static int (*real_time)(clockid_t, struct timespec *);
static int owner, fd, n;
static uint64_t stamp[256], base;
static struct perf_event_mmap_page *meta;
static int address(struct dl_phdr_info *i, size_t size, void *data) {
    base = i->dlpi_addr;
    return 1;
}
__attribute__((constructor)) static void init(void) {
    real_time = dlsym(RTLD_NEXT, "clock_gettime");
    owner = gettid();
    dl_iterate_phdr(address, NULL);
    struct perf_event_attr a = {.type = PERF_TYPE_HARDWARE,
                                .size = sizeof a,
                                .config = atoi(getenv("LP_EVENT")),
                                .exclude_kernel = 1,
                                .exclude_hv = 1,
                                .pinned = 1,
                                .sample_type = PERF_SAMPLE_IP | PERF_SAMPLE_TIME,
                                .sample_period = strtol(getenv("LP_PERIOD"), NULL, 10),
                                .use_clockid = 1,
                                .clockid = CLOCK_MONOTONIC,
                                .disabled = 1};
    fd = syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
    if (fd < 0) {
        perror("perf_event_open");
        exit(2);
    }
    meta = mmap(NULL, 1025 * 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (meta == MAP_FAILED) {
        perror("perf mmap");
        exit(2);
    }
}
static void dump(void);
int clock_gettime(clockid_t id, struct timespec *out) {
    if (!real_time)
        real_time = dlsym(RTLD_NEXT, "clock_gettime");
    int rc = real_time(id, out);
    if (!rc && id == CLOCK_MONOTONIC && gettid() == owner) {
        if (n == 256)
            abort();
        stamp[n++] = out->tv_sec * 1000000000UL + out->tv_nsec;
        if (n == 3 && ioctl(fd, PERF_EVENT_IOC_ENABLE, 0))
            abort();
        if (n == 17)
            dump();
    }
    return rc;
}
static void dump(void) {
    if (ioctl(fd, PERF_EVENT_IOC_DISABLE, 0))
        abort();
    size_t bytes = __atomic_load_n(&meta->data_head, __ATOMIC_ACQUIRE);
    if (bytes == 0 || bytes >= meta->data_size)
        abort();
    FILE *f = fopen("samples.bin", "wb");
    if (!f || fwrite(&base, 8, 1, f) != 1 || fwrite(&n, 4, 1, f) != 1 ||
        fwrite(stamp, 8, n, f) != n ||
        fwrite((char *)meta + meta->data_offset, 1, bytes, f) != bytes || fclose(f))
        abort();
}
