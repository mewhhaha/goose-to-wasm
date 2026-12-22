/* Linked only into the native Linux x86-64 compiler. The frozen Goose
   runtime has no region allocator hook. Match the two calls in its
   gs_os_reserve, leaving smaller retries, trims and other mappings alone. */
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <unistd.h>

#define REGION (2UL << 30)
#define GUARD (1UL << 20)
#define HUGE (2UL << 20)
#define PREFIX (512UL << 10)

extern void *__real_mmap(void *, size_t, int, int, int, off_t);
extern int __real_madvise(void *, size_t, int);

static pthread_once_t once = PTHREAD_ONCE_INIT;
static int enabled;
static _Thread_local void *pending;

/* A self-build can commit another 100-150 MiB. Check the visible cgroup
   v2 limits, including parents (a container may expose only the root). */
static int tight_limit(void) {
    char path[PATH_MAX], line[PATH_MAX];
    FILE *groups = fopen("/proc/self/cgroup", "r");
    if (!groups) return 1;
    int found = 0;
    while (fgets(line, sizeof line, groups)) {
        if (strncmp(line, "0::/", 4) == 0) {
            found = 1;
            break;
        }
    }
    fclose(groups);
    if (!found || !strchr(line, '\n')) return 1;
    line[strcspn(line, "\n")] = 0;
    char *group = line + 3;
    if (strstr(group, "/..")) return 1;
    if (!strcmp(group, "/")) *group = 0;
    for (;;) {
        if (snprintf(path, sizeof path, "/sys/fs/cgroup%s/memory.max", group) >= (int)sizeof path)
            return 1;
        FILE *f = fopen(path, "r");
        if (f) {
            char val[64];
            int ok = fgets(val, sizeof val, f) != NULL;
            fclose(f);
            if (!ok) return 1;
            if (strncmp(val, "max", 3) != 0 || (val[3] != '\n' && val[3] != '\0')) {
                char *end = NULL;
                errno = 0;
                unsigned long bytes = strtoul(val, &end, 10);
                if (errno || end == val || (*end != '\n' && *end != '\0') || bytes < (1UL << 30))
                    return 1;
            }
        } else if (errno != ENOENT && errno != ENOTDIR) {
            return 1;
        }
        char *slash = strrchr(group, '/');
        if (!slash) return 0;
        *slash = 0;
    }
}

static void init_pages(void) {
    const char *opt = getenv("GOOSEW_HUGE_PAGES");
    if (opt && !strcmp(opt, "0")) return;
    if (sysconf(_SC_PAGESIZE) != 4096 || sysconf(_SC_PHYS_PAGES) < (1L << 18)) return;
    if (prctl(PR_GET_THP_DISABLE, 0, 0, 0, 0) != 0 || tight_limit()) return;
    FILE *policy = fopen("/sys/kernel/mm/transparent_hugepage/enabled", "r");
    if (!policy) return;
    char buf[128];
    enabled = fgets(buf, sizeof buf, policy) && !strstr(buf, "[never]");
    fclose(policy);
}

void *__wrap_mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {
    pending = NULL;
    if (!addr && len == REGION + GUARD && prot == (PROT_READ | PROT_WRITE) &&
        flags == (MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE) && fd == -1 && !off) {
        pthread_once(&once, init_pages);
        if (enabled) {
            /* The first full huge page starts after the ordinary prefix.
               Return exactly len bytes. The runtime protects the guard
               and records and releases the mapping as usual. */
            char *raw = __real_mmap(NULL, len + HUGE, prot, flags, fd, off);
            if (raw != MAP_FAILED) {
                size_t skip = -((uintptr_t)raw + PREFIX) & (HUGE - 1);
                char *base = raw + skip;
                if (skip && munmap(raw, skip)) {
                    munmap(raw, len + HUGE);
                } else if (munmap(base + len, HUGE - skip)) {
                    munmap(base, len + HUGE - skip);
                } else {
                    pending = base;
                    return base;
                }
            }
        }
    }
    return __real_mmap(addr, len, prot, flags, fd, off);
}

int __wrap_madvise(void *addr, size_t len, int advice) {
    void *base = pending;
    pending = NULL;
    if (base && addr == base && len == HUGE && advice == MADV_NOHUGEPAGE) {
        /* Advise the whole usable VMA to avoid splitting it. Only full
           aligned pages fit, and the PROT_NONE guard is outside it. */
        if (!__real_madvise(base, REGION, MADV_HUGEPAGE)) return 0;
    }
    return __real_madvise(addr, len, advice);
}
