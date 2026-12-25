/* Exercise the pinned runtime's actual reserve, discard and release calls.
   Simulate a refusal of the batch, of its protection or of huge-page advice.
   No physical huge pages or changes to the host policy are required. */
#include "../native/runtime/runtime.h"
#include "../selfhost/compiler_regions.c"
#define mmap __wrap_mmap
#define mprotect __wrap_mprotect
#define madvise __wrap_madvise
#include "../native/runtime/runtime_impl.h"
#undef madvise
#undef mprotect
#undef mmap
#include <assert.h>
#include <errno.h>
#include <pthread.h>

static int reject_batch, reject_advice, reject_access;
static _Atomic int batches, ordinary, promoted, suppressed, guards;

void *__real_mmap(void *p, size_t n, int prot, int flags, int fd, off_t off) {
    if (n > REGION + GUARD) {
        ++batches;
        if (reject_batch) return MAP_FAILED;
    } else {
        ++ordinary;
    }
    return mmap(p, n, prot, flags, fd, off);
}

int __real_mprotect(void *p, size_t n, int prot) {
    if (prot == PROT_NONE) ++guards;
    else if (reject_access) return -1;
    return mprotect(p, n, prot);
}

int __real_madvise(void *p, size_t n, int hint) {
    if (hint == MADV_HUGEPAGE) {
        ++promoted;
        if (reject_advice) return -1;
        return 0;
    }
    if (hint == MADV_NOHUGEPAGE) ++suppressed;
    return madvise(p, n, hint);
}

static void exercise(size_t usable, int aligned, int check_unmapped) {
    gs_region r = {.usable = usable, .size = usable + GS_STACK_GAP};
    r.base = gs_os_reserve(usable, r.size);
    assert(r.base);
    if (aligned) assert(((uintptr_t)r.base + (512 << 10)) % (2 << 20) == 0);
    r.base[0] = 3;
    r.base[usable - 1] = 4;
    assert(gs_discard_pages((uintptr_t)r.base, 4096));
    assert(!r.base[0] && r.base[usable - 1] == 4);
    /* The first guard byte must still be inaccessible. */
    int fds[2];
    assert(pipe(fds) == 0);
    assert(write(fds[1], r.base + usable, 1) == -1 && errno == EFAULT);
    close(fds[0]);
    close(fds[1]);
    gs_release_region(&r);
    if (check_unmapped) {
        unsigned char vec;
        assert(mincore(r.base, 4096, &vec) < 0 && errno == ENOMEM);
        assert(mincore(r.base + r.size - 4096, 4096, &vec) < 0 && errno == ENOMEM);
    }
}

static void *worker_exercise(void *arg) {
    (void)arg;
    /* Concurrent threads may immediately reuse an unmapped VA range, so omit
       post-munmap mincore while still verifying alignment, guard, and THP. */
    exercise(GS_STACK_RESERVE, 1, 0);
    return NULL;
}

int main(void) {
    assert(!setenv("GOOSEW_HUGE_PAGES", "0", 1));
    /* One batch serves many regions, and needs no other call for a guard. */
    for (int i = 0; i < BATCH; ++i) exercise(GS_STACK_RESERVE, 1, 1);
    assert(batches == 1 && suppressed == BATCH && !ordinary && !promoted && !guards);
    exercise(GS_STACK_RESERVE, 1, 1);
    assert(batches == 2 && suppressed == BATCH + 1);
    suppressed = 0;
    enabled = 1;
    left = 0;
    exercise(GS_STACK_RESERVE, 1, 1);
    exercise(GS_STACK_RESERVE, 1, 1);
    assert(batches == 3 && promoted == 1 && !suppressed);
    /* Each thread has batches of its own, with the same alignment and advice. */
    pthread_t threads[4];
    for (int i = 0; i < 4; ++i) assert(pthread_create(&threads[i], NULL, worker_exercise, NULL) == 0);
    for (int i = 0; i < 4; ++i) assert(pthread_join(threads[i], NULL) == 0);
    assert(batches == 7 && promoted == 5 && !suppressed && !ordinary && !guards);
    /* What a batch can't give comes from the ordinary calls. */
    reject_access = 1;
    exercise(GS_STACK_RESERVE, 0, 1);
    assert(batches == 7 && ordinary == 1 && suppressed == 1 && guards == 1);
    reject_access = 0;
    left = 0;
    reject_advice = 1;
    exercise(GS_STACK_RESERVE, 0, 1);
    assert(batches == 8 && promoted == 6 && ordinary == 2 && suppressed == 2 && guards == 2);
    reject_batch = 1;
    exercise(GS_STACK_RESERVE, 0, 1);
    assert(batches == 9 && promoted == 6 && ordinary == 3 && suppressed == 3 && guards == 3);
    exercise(GS_STACK_RESERVE / 2, 0, 1);
    assert(batches == 9 && ordinary == 4 && suppressed == 4 && guards == 4);
}
