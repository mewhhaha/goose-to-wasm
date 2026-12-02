#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <link.h>
#include <linux/perf_event.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

typedef struct { uint64_t ip, time, address; } Fault;
static int event_fd = -1;
static struct perf_event_mmap_page *ring;
static size_t ring_length;

static void fault_begin(void) {
    struct perf_event_attr attr = {
        .type = PERF_TYPE_SOFTWARE, .size = sizeof attr, .config = PERF_COUNT_SW_PAGE_FAULTS_MIN,
        .sample_period = 1, .sample_type = PERF_SAMPLE_IP | PERF_SAMPLE_TIME | PERF_SAMPLE_ADDR,
        .disabled = 1, .exclude_kernel = 1, .exclude_hv = 1,
        .use_clockid = 1, .clockid = CLOCK_MONOTONIC,
    };
    event_fd = (int)syscall(SYS_perf_event_open, &attr, 0, -1, -1, PERF_FLAG_FD_CLOEXEC);
    if (event_fd < 0) {
        dprintf(STDERR_FILENO, "LIVE_POST_FAULT_ERROR open %d\n", errno);
        return;
    }
    ring_length = (size_t)sysconf(_SC_PAGESIZE) * 2049;
    ring = mmap(NULL, ring_length, PROT_READ | PROT_WRITE, MAP_SHARED, event_fd, 0);
    if (ring == MAP_FAILED || ioctl(event_fd, PERF_EVENT_IOC_ENABLE, 0) != 0) {
        dprintf(STDERR_FILENO, "LIVE_POST_FAULT_ERROR buffer %d\n", errno);
        if (ring != MAP_FAILED) munmap(ring, ring_length);
        close(event_fd);
        event_fd = -1;
    }
}

static void fault_copy(void *destination, size_t count, uint64_t position) {
    const unsigned char *data = (const unsigned char *)ring + ring->data_offset;
    unsigned char *out = destination;
    for (size_t i = 0; i < count; ++i)
        out[i] = data[(position + i) & (ring->data_size - 1)];
}

static int fault_base(struct dl_phdr_info *info, size_t size, void *out) {
    (void)size;
    *(uintptr_t *)out = info->dlpi_addr;
    return 1;
}

static void fault_end(void) {
    if (ioctl(event_fd, PERF_EVENT_IOC_DISABLE, 0) != 0) abort();
    uint64_t head = __atomic_load_n(&ring->data_head, __ATOMIC_ACQUIRE);
    uint64_t position = ring->data_tail;
    if (head < position || head - position > ring->data_size) abort();
    char name[4096];
    long pid = (long)getpid();
    int length = snprintf(name, sizeof name, "%s/%ld.faults",
                          getenv("GOOSE_POSTCHECK_FAULT_DIR"), pid);
    if (length < 0 || (size_t)length >= sizeof name) abort();
    FILE *out = fopen(name, "wb");
    if (!out) abort();
    uint64_t samples = 0, lost = 0;
    while (position < head) {
        struct perf_event_header header;
        fault_copy(&header, sizeof header, position);
        if (header.size < sizeof header || header.size > head - position) abort();
        if (header.type == PERF_RECORD_SAMPLE) {
            Fault sample;
            if (header.size != sizeof header + sizeof sample) abort();
            fault_copy(&sample, sizeof sample, position + sizeof header);
            if (fwrite(&sample, sizeof sample, 1, out) != 1) abort();
            ++samples;
        } else if (header.type == PERF_RECORD_LOST) {
            uint64_t record[2];
            if (header.size != sizeof header + sizeof record) abort();
            fault_copy(record, sizeof record, position + sizeof header);
            lost += record[1];
        }
        position += header.size;
    }
    if (fclose(out) != 0) abort();
    uintptr_t base;
    dl_iterate_phdr(fault_base, &base);
    dprintf(STDERR_FILENO, "LIVE_POST_FAULT_FILE %ld %" PRIxPTR " %" PRIu64 " %" PRIu64 "\n",
            pid, base, samples, lost);
    munmap(ring, ring_length);
    close(event_fd);
    event_fd = -1;
}

int fprintf(FILE *stream, const char *format, ...) {
    va_list arguments;
    va_start(arguments, format);
    if (stream == stderr && getenv("GOOSE_POSTCHECK_FAULT_DIR")) {
        if (strncmp(format, "LIVE_POST_ATTEMPT ", 18) == 0 && event_fd < 0) fault_begin();
        if (strncmp(format, "LIVE_POST_PHASE ", 16) == 0 && event_fd >= 0) {
            va_list phase_args;
            va_copy(phase_args, arguments);
            const char *phase = va_arg(phase_args, const char *);
            va_end(phase_args);
            struct timespec time;
            clock_gettime(CLOCK_MONOTONIC, &time);
            uint64_t now = (uint64_t)time.tv_sec * 1000000000 + (uint64_t)time.tv_nsec;
            dprintf(STDERR_FILENO, "LIVE_POST_FAULT_MARK %s %" PRIu64 "\n", phase, now);
            if (strcmp(phase, "total") == 0) fault_end();
        }
    }
    int result = vfprintf(stream, format, arguments);
    va_end(arguments);
    return result;
}
