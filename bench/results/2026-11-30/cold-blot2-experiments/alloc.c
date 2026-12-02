#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

static int keep_huge_pages;
__attribute__((constructor)) static void init(void) {
    keep_huge_pages = getenv("GOOSE_KEEP_HUGE_PAGES") != NULL;
}

int madvise(void *address, size_t size, int advice) {
    if (keep_huge_pages && advice == MADV_NOHUGEPAGE)
        return 0;
    return syscall(SYS_madvise, address, size, advice);
}
