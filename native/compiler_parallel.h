/* Native thread pool for deterministic parallel compiler stages.
   Built over the pinned Goose runtime thread API (gs_thread_start,
   gs_thread_wait, gs_hardware_threads) so native/runtime files stay untouched.
   Supports two independent pools (pool 0: main/frontend/lifetimes,
   pool 1: overlap backend) so both sides can run multi-core simultaneously. */
#if GS_NEED_THREADS
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <sys/stat.h>
#else
#include <pthread.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
#ifdef __linux__
#include <sys/mman.h>
#endif
#ifndef G_SHARED
#define G_SHARED static
#endif

#ifdef _WIN32
typedef SRWLOCK GPoolMutex;
typedef CONDITION_VARIABLE GPoolCond;
#define g_cp_mutex_init(m)     InitializeSRWLock(m)
#define g_cp_cond_init(c)      InitializeConditionVariable(c)
#define g_cp_mutex_lock(m)     AcquireSRWLockExclusive(m)
#define g_cp_mutex_unlock(m)   ReleaseSRWLockExclusive(m)
#define g_cp_cond_wait(c, m)   SleepConditionVariableSRW((c), (m), INFINITE, 0)
#define g_cp_cond_broadcast(c) WakeAllConditionVariable(c)
#else
typedef pthread_mutex_t GPoolMutex;
typedef pthread_cond_t GPoolCond;
#define g_cp_mutex_init(m)     pthread_mutex_init((m), NULL)
#define g_cp_cond_init(c)      pthread_cond_init((c), NULL)
#define g_cp_mutex_lock(m)     pthread_mutex_lock(m)
#define g_cp_mutex_unlock(m)   pthread_mutex_unlock(m)
#define g_cp_cond_wait(c, m)   pthread_cond_wait((c), (m))
#define g_cp_cond_broadcast(c) pthread_cond_broadcast(c)
#endif

#define G_CPOOL_MAX_WORKERS 31
#define G_CPOOL_COUNT 2

typedef struct {
    GRef ctx;
    GSlice out;
} GPoolCall2;

typedef struct {
    int64_t pool_id;
    int64_t slot;
} GPoolWorkerArg;

typedef void (*GPoolRangeFn)(int64_t g_base, const void *pkt, int64_t begin, int64_t end);

typedef struct {
    GPoolMutex lock;
    GPoolCond work_cv;
    GPoolCond done_cv;
    GPoolMutex barrier_lock;
    GPoolCond barrier_cv;
    uint64_t barrier_gen;
    int64_t barrier_arrived;
    int64_t spmd_next;
    GPoolMutex shared_lock[2];
    GPoolCond shared_cv;
    int initialized;
    int stop;
    int in_flight;
    int spmd_mode;
    int64_t spmd_count;
    int64_t spmd_done;
    int spmd_discard;
    int64_t worker_regions;
    int64_t spawned;
    int64_t worker_ids[G_CPOOL_MAX_WORKERS];
    uint64_t generation;
    int64_t active;
    int64_t next_index;
    int64_t total;
    int64_t chunk_size;
    int64_t participants;
    int64_t max_workers;
    GPoolRangeFn fn;
    const void *pkt;
    void *main_gl;
} GCompilerPool;

G_SHARED GCompilerPool g_cpools[G_CPOOL_COUNT];
G_SHARED int g_cpool_shutdown_registered;
G_SHARED GS_TLS int g_cpool_id;

static int64_t g_cpool_default_jobs(void) {
    int64_t n = gs_hardware_threads();
    if (n < 1) n = 1;
    if (n > 16) n = 16;
    if (n > G_CPOOL_MAX_WORKERS + 1) n = G_CPOOL_MAX_WORKERS + 1;
    return n;
}

static void g_cpool_init_one(GCompilerPool *pool, int64_t worker_regions) {
    if (pool->initialized) return;
    g_cp_mutex_init(&pool->lock);
    g_cp_cond_init(&pool->work_cv);
    g_cp_cond_init(&pool->done_cv);
    g_cp_mutex_init(&pool->barrier_lock);
    g_cp_cond_init(&pool->barrier_cv);
    g_cp_mutex_init(&pool->shared_lock[0]);
    g_cp_mutex_init(&pool->shared_lock[1]);
    g_cp_cond_init(&pool->shared_cv);
    pool->worker_regions = worker_regions;
    pool->initialized = 1;
}

static void g_cpool_shutdown(void);

static void g_cpool_init(int64_t worker_regions) {
    for (int i = 0; i < G_CPOOL_COUNT; i++) {
        g_cpool_init_one(&g_cpools[i], worker_regions);
    }
    g_cpool_id = 0;
    if (!g_cpool_shutdown_registered) {
        g_cpool_shutdown_registered = 1;
        atexit(g_cpool_shutdown);
    }
}

static void g_cpool_barrier(void) {
    int pid = g_cpool_id;
    if (pid < 0 || pid >= G_CPOOL_COUNT) pid = 0;
    GCompilerPool *pool = &g_cpools[pid];
    if (!pool->initialized || !pool->spmd_mode || pool->spmd_count <= 1) return;
    g_cp_mutex_lock(&pool->barrier_lock);
    uint64_t gen = pool->barrier_gen;
    pool->barrier_arrived++;
    if (pool->barrier_arrived == pool->spmd_count) {
        pool->barrier_arrived = 0;
        pool->spmd_next = 0;
        pool->barrier_gen = gen + 1;
        g_cp_cond_broadcast(&pool->barrier_cv);
    } else {
        while (pool->barrier_gen == gen) {
            g_cp_cond_wait(&pool->barrier_cv, &pool->barrier_lock);
        }
    }
    g_cp_mutex_unlock(&pool->barrier_lock);
}

static int64_t g_cpool_spmd_claim(int64_t total) {
    int pid = g_cpool_id;
    if (pid < 0 || pid >= G_CPOOL_COUNT) pid = 0;
    GCompilerPool *pool = &g_cpools[pid];
    if (!pool->initialized || !pool->spmd_mode || total <= 0) return -1;
#if defined(_MSC_VER) && !defined(__clang__)
    int64_t idx = InterlockedExchangeAdd64(&pool->spmd_next, 1);
#else
    int64_t idx = __atomic_fetch_add(&pool->spmd_next, 1, __ATOMIC_ACQ_REL);
#endif
    return idx < total ? idx : -1;
}

static GCompilerPool *g_cpool_spmd_pool(void) {
    int pid = g_cpool_id;
    GCompilerPool *pool = &g_cpools[pid < 0 || pid >= G_CPOOL_COUNT ? 0 : pid];
    return pool->initialized && pool->spmd_mode ? pool : NULL;
}

static void g_cpool_lock(int64_t which) {
    GCompilerPool *pool = g_cpool_spmd_pool();
    if (!pool) return;
    GPoolMutex *lock = &pool->shared_lock[which & 1];
#ifndef _WIN32
    /* Held for less than a microsecond as a rule, and to sleep and wake up
       takes longer. Windows' locks do this themselves. */
    for (int tries = 0; tries < 100; tries++) {
        if (pthread_mutex_trylock(lock) == 0) return;
        for (int i = 0; i < 8; i++) {
#if defined(__x86_64__) || defined(__i386__)
            __builtin_ia32_pause();
#elif defined(__aarch64__)
            __asm__ volatile("yield");
#endif
        }
    }
#endif
    g_cp_mutex_lock(lock);
}

static void g_cpool_unlock(int64_t which) {
    GCompilerPool *pool = g_cpool_spmd_pool();
    if (pool) g_cp_mutex_unlock(&pool->shared_lock[which & 1]);
}

static void g_cpool_wait(void) {
    GCompilerPool *pool = g_cpool_spmd_pool();
    if (pool) g_cp_cond_wait(&pool->shared_cv, &pool->shared_lock[0]);
}

static void g_cpool_wake(void) {
    GCompilerPool *pool = g_cpool_spmd_pool();
    if (pool) g_cp_cond_broadcast(&pool->shared_cv);
}

static void g_cpool_fence(void) {
#if defined(_MSC_VER) && !defined(__clang__)
    MemoryBarrier();
#else
    __atomic_thread_fence(__ATOMIC_RELEASE);
#endif
}

/* Free on x64, where loads keep their order. */
static void g_cpool_read_fence(void) {
#if defined(_MSC_VER) && !defined(__clang__)
    MemoryBarrier();
#else
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
#endif
}

#ifdef __linux__
typedef struct {
    GRegion *region;
    uintptr_t start, end;
} GPoolScratch;

G_SHARED GS_TLS GPoolScratch g_cpool_scratch[2];
G_SHARED GS_TLS unsigned g_cpool_scratch_count;

/* The parser passes its two private arrays after installing all their records.
   Keep their populated extents before the callback restores the region tops. */
static void g_cpool_note_scratch(GRef ref, int64_t width, int64_t len) {
    if (width <= 0 || len < ((2u << 20) + width - 1) / width ||
        g_cpool_scratch_count == sizeof g_cpool_scratch / sizeof *g_cpool_scratch) return;
    GArray a;
    memcpy(&a, g_address(ref), sizeof a);
    if (!a.region || a.data == &g_empty_byte) return;
    uintptr_t start = (uintptr_t)a.data;
    uintptr_t base = (uintptr_t)a.region->base;
    if (start < base || start - base > a.region->usable ||
        (uint64_t)len > (a.region->usable - (start - base)) / (uint64_t)width) return;
    g_cpool_scratch[g_cpool_scratch_count++] =
        (GPoolScratch){a.region, start, start + (size_t)len * (size_t)width};
}

static void g_cpool_discard_scratch(void) {
    long size = sysconf(_SC_PAGESIZE);
    if (size > 0) {
        uintptr_t page = (uintptr_t)size;
        for (unsigned i = 0; i < g_cpool_scratch_count; i++) {
            GPoolScratch a = g_cpool_scratch[i];
            uintptr_t live = (uintptr_t)a.region->stack.top;
            uintptr_t start = a.start > live ? a.start : live;
            start = (start + page - 1) / page * page;
            uintptr_t end = a.end / page * page;
            if (start < end) (void)madvise((void *)start, end - start, MADV_DONTNEED);
        }
    }
    g_cpool_scratch_count = 0;
}
#endif

static void g_cpool_grow_array(GRef ref, int64_t width, int64_t new_len) {
    int64_t old_len = g_len(ref, 3, -1, 0);
#ifdef __linux__
    if (new_len == -1) g_cpool_note_scratch(ref, width, old_len);
#endif
    if (new_len <= old_len) return;
    g_reserve(ref, 3, -1, 0, width, new_len);
    g_set_len(ref, 3, -1, 0, new_len);
#if defined(_WIN32) || defined(GS_POSIX_COMMIT_ON_FAULT)
    GArray a;
    memcpy(&a, g_address(ref), sizeof a);
    if (a.data && a.data != &g_empty_byte && width > 0) {
        size_t old_bytes = (size_t)old_len * (size_t)width;
        size_t new_bytes = (size_t)new_len * (size_t)width;
        for (size_t off = old_bytes; off < new_bytes; off += 4096) a.data[off] = 0;
        if (new_bytes > old_bytes) a.data[new_bytes - 1] = 0;
    }
#endif
}

static void g_cpool_ahead(GRef ref, int64_t width, int64_t first, int64_t stop) {
#if defined(__GNUC__) || defined(__clang__)
    GArray a;
    memcpy(&a, g_address(ref), sizeof a);
    int64_t len = g_len(ref, 3, -1, 0);
    if (stop > len) stop = len;
    if (first < 0 || first >= stop) return;
    const char *at = (const char *)a.data + first * width, *end = (const char *)a.data + stop * width;
    for (; at < end; at += 64) __builtin_prefetch(at, 0, 2);
#else
    (void)ref; (void)width; (void)first; (void)stop;
#endif
}

static int64_t g_cpool_take_chunk(GCompilerPool *pool, int64_t *out_end) {
    int64_t begin = pool->next_index;
    int64_t total = pool->total;
    if (begin >= total) {
        *out_end = begin;
        return begin;
    }
    int64_t rem = total - begin;
    int64_t denom = pool->participants * 2;
    int64_t step = denom > 0 ? rem / denom : 1;
    if (step < 1) step = 1;
    if (step > pool->chunk_size) step = pool->chunk_size;
    int64_t end = begin + step;
    if (end > total) end = total;
    pool->next_index = end;
    *out_end = end;
    return begin;
}

static void g_cpool_worker_release(void) {
    g_transfer_drop();
    g_region_pool_release();
}

static void g_cpool_worker_entry(uint8_t *arg) {
    GPoolWorkerArg warg;
    memcpy(&warg, arg, sizeof warg);
    int pid = (int)warg.pool_id;
    int64_t slot = warg.slot;
    g_cpool_id = pid;
    GCompilerPool *pool = &g_cpools[pid];
    g_stack_check_init();
    g_region_pool_begin(pool->worker_regions);
    uint64_t seen_gen = 0;
    for (;;) {
        g_cp_mutex_lock(&pool->lock);
        while (!pool->stop &&
               (!pool->in_flight || pool->generation == seen_gen ||
                slot >= pool->max_workers ||
                (!pool->spmd_mode && pool->next_index >= pool->total))) {
            g_cp_cond_wait(&pool->work_cv, &pool->lock);
        }
        if (pool->stop) {
            gs_gl = NULL;
            g_cp_mutex_unlock(&pool->lock);
            break;
        }
        seen_gen = pool->generation;
        gs_gl = pool->main_gl;
        GPoolRangeFn fn = pool->fn;
        const void *pkt = pool->pkt;
        int spmd = pool->spmd_mode;
        int64_t spmd_count = pool->spmd_count;
        pool->active++;
        if (spmd) {
            g_cp_mutex_unlock(&pool->lock);
            fn(0, pkt, slot + 1, spmd_count);
            g_cp_mutex_lock(&pool->lock);
            pool->active--;
            pool->spmd_done++;
            if (pool->spmd_done >= pool->max_workers && pool->active == 0) {
                g_cp_cond_broadcast(&pool->done_cv);
            }
#ifdef __linux__
            if (g_cpool_scratch_count) {
                pool->spmd_discard = 1;
                // Let all workers finish installing before invalidating pages.
                while (pool->in_flight && pool->generation == seen_gen)
                    g_cp_cond_wait(&pool->work_cv, &pool->lock);
                g_cp_mutex_unlock(&pool->lock);
                g_cpool_discard_scratch();
                continue;
            }
#endif
        } else {
            for (;;) {
                int64_t end = 0;
                int64_t begin = g_cpool_take_chunk(pool, &end);
                if (begin >= end) break;
                g_cp_mutex_unlock(&pool->lock);
                fn(0, pkt, begin, end);
                g_cp_mutex_lock(&pool->lock);
            }
            pool->active--;
            if (pool->active == 0 && pool->next_index >= pool->total) {
                g_cp_cond_broadcast(&pool->done_cv);
            }
        }
        g_cp_mutex_unlock(&pool->lock);
    }
}

static void g_cpool_shutdown_one(GCompilerPool *pool) {
    if (!pool->initialized) return;
    int64_t ids[G_CPOOL_MAX_WORKERS];
    int64_t count = 0;
    g_cp_mutex_lock(&pool->lock);
    count = pool->spawned;
    if (count == 0) {
        g_cp_mutex_unlock(&pool->lock);
        return;
    }
    for (int64_t i = 0; i < count; i++) ids[i] = pool->worker_ids[i];
    pool->stop = 1;
    g_cp_cond_broadcast(&pool->work_cv);
    g_cp_mutex_unlock(&pool->lock);
    for (int64_t i = 0; i < count; i++) {
        gs_thread_wait(ids[i], NULL, NULL, "<cpool>", 0);
    }
    g_cp_mutex_lock(&pool->lock);
    pool->spawned = 0;
    pool->stop = 0;
    g_cp_mutex_unlock(&pool->lock);
}

static void g_cpool_overlap_join_parked(void);

static void g_cpool_shutdown(void) {
    g_cpool_overlap_join_parked();
    for (int i = 0; i < G_CPOOL_COUNT; i++) {
        g_cpool_shutdown_one(&g_cpools[i]);
    }
}

static void g_cpool_ensure_workers_locked(int pid, GCompilerPool *pool, int64_t want_workers) {
    // Publish the current dispatch owner's globals along with its work.
    pool->main_gl = gs_gl;
    while (pool->spawned < want_workers) {
        GPoolWorkerArg warg = { (int64_t)pid, pool->spawned };
        int64_t id = gs_thread_start(g_worker_run, g_cpool_worker_release,
                                     g_cpool_worker_entry, &warg, (int64_t)sizeof warg, 0);
        pool->worker_ids[warg.slot] = id;
        pool->spawned++;
    }
}

static uint8_t g_cpool_run(int64_t jobs, int64_t total, int64_t main_base,
                           GPoolRangeFn fn, const void *pkt) {
    int pid = g_cpool_id;
    if (pid < 0 || pid >= G_CPOOL_COUNT) pid = 0;
    GCompilerPool *pool = &g_cpools[pid];
    if (!pool->initialized || jobs <= 1 || total <= 1 || pool->in_flight) return 0;
    int64_t participants = jobs;
    if (participants > G_CPOOL_MAX_WORKERS + 1) participants = G_CPOOL_MAX_WORKERS + 1;
    if (participants > total) participants = total;
    if (participants <= 1) return 0;
    int64_t want_workers = participants - 1;

    g_cp_mutex_lock(&pool->lock);
    if (pool->in_flight || pool->stop) {
        g_cp_mutex_unlock(&pool->lock);
        return 0;
    }
    g_cpool_ensure_workers_locked(pid, pool, want_workers);
    pool->spmd_mode = 0;
    pool->spmd_count = 0;
    pool->spmd_done = 0;
    pool->in_flight = 1;
    pool->fn = fn;
    pool->pkt = pkt;
    pool->next_index = 0;
    pool->total = total;
    pool->participants = participants;
    pool->max_workers = want_workers;
    int64_t max_chunk = total / (participants * 4);
    if (max_chunk < 1) max_chunk = 1;
    if (max_chunk > 64) max_chunk = 64;
    pool->chunk_size = max_chunk;
    pool->generation++;
    g_cp_cond_broadcast(&pool->work_cv);

    for (;;) {
        int64_t end = 0;
        int64_t begin = g_cpool_take_chunk(pool, &end);
        if (begin >= end) break;
        g_cp_mutex_unlock(&pool->lock);
        fn(main_base, pkt, begin, end);
        g_cp_mutex_lock(&pool->lock);
    }
    while (pool->active > 0) {
        g_cp_cond_wait(&pool->done_cv, &pool->lock);
    }
    pool->in_flight = 0;
    pool->fn = NULL;
    pool->pkt = NULL;
    pool->max_workers = 0;
    g_cp_mutex_unlock(&pool->lock);
    return 1;
}

static uint8_t g_cpool_run_spmd(int64_t jobs, int64_t max_threads, int64_t main_base,
                                GPoolRangeFn fn, const void *pkt) {
    int pid = g_cpool_id;
    if (pid < 0 || pid >= G_CPOOL_COUNT) pid = 0;
    GCompilerPool *pool = &g_cpools[pid];
    if (!pool->initialized || jobs <= 1 || max_threads <= 1 || pool->in_flight) return 0;
    int64_t participants = jobs;
    if (participants > G_CPOOL_MAX_WORKERS + 1) participants = G_CPOOL_MAX_WORKERS + 1;
    if (participants > max_threads) participants = max_threads;
    if (participants <= 1) return 0;
    int64_t want_workers = participants - 1;

    g_cp_mutex_lock(&pool->lock);
    if (pool->in_flight || pool->stop) {
        g_cp_mutex_unlock(&pool->lock);
        return 0;
    }
    g_cpool_ensure_workers_locked(pid, pool, want_workers);
    pool->spmd_mode = 1;
    pool->spmd_count = participants;
    pool->spmd_done = 0;
    pool->spmd_discard = 0;
    pool->spmd_next = 0;
    pool->barrier_arrived = 0;
    pool->in_flight = 1;
    pool->fn = fn;
    pool->pkt = pkt;
    pool->next_index = 0;
    pool->total = 1;
    pool->participants = participants;
    pool->max_workers = want_workers;
    pool->generation++;
    g_cp_cond_broadcast(&pool->work_cv);
    g_cp_mutex_unlock(&pool->lock);

    fn(main_base, pkt, 0, participants);

    g_cp_mutex_lock(&pool->lock);
    while (pool->spmd_done < want_workers || pool->active > 0) {
        g_cp_cond_wait(&pool->done_cv, &pool->lock);
    }
    pool->in_flight = 0;
    pool->spmd_mode = 0;
    pool->spmd_count = 0;
    pool->fn = NULL;
    pool->pkt = NULL;
    pool->max_workers = 0;
    if (pool->spmd_discard) g_cp_cond_broadcast(&pool->work_cv);
    g_cp_mutex_unlock(&pool->lock);
    return 1;
}

typedef void (*GOverlapWorkerFn)(int64_t g_base, GRef ctx, GRef out);

typedef struct {
    GPoolMutex lock;
    GPoolCond cv;
    int initialized;
    int active;
    int copied;
    int done;
    int failed;
    int release;
    int parked;
    int64_t tid;
    GOverlapWorkerFn fn;
    GRef ctx;
    GRef out;
    uint8_t *ctx_buf;
    size_t ctx_cap;
    uint8_t *stash;
    size_t stash_len;
} GOverlapState;

G_SHARED GOverlapState g_cpool_overlap;

static int64_t g_cpool_file_size(GSlice path) {
    if (path.len <= 0 || path.len >= 4096) return 0;
    char buf[4096];
    memcpy(buf, g_address(path.base), (size_t)path.len);
    buf[path.len] = 0;
#ifdef _WIN32
    struct _stat64 st;
    if (_stat64(buf, &st) != 0) return 0;
    return (int64_t)st.st_size;
#else
    struct stat st;
    if (stat(buf, &st) != 0) return 0;
    return (int64_t)st.st_size;
#endif
}

static void g_cpool_overlap_copied(void) {
    if (!g_cpool_overlap.initialized) return;
    g_cp_mutex_lock(&g_cpool_overlap.lock);
#if defined(_MSC_VER) && !defined(__clang__)
    InterlockedExchange((volatile long *)&g_cpool_overlap.copied, 1);
#else
    __atomic_store_n(&g_cpool_overlap.copied, 1, __ATOMIC_RELEASE);
#endif
    g_cp_cond_broadcast(&g_cpool_overlap.cv);
    g_cp_mutex_unlock(&g_cpool_overlap.lock);
}

static void g_cpool_overlap_wait_copied(void) {
    if (!g_cpool_overlap.initialized || !g_cpool_overlap.active) return;
#if defined(_MSC_VER) && !defined(__clang__)
    if (InterlockedCompareExchange((volatile long *)&g_cpool_overlap.copied, 0, 0)) return;
#else
    if (__atomic_load_n(&g_cpool_overlap.copied, __ATOMIC_ACQUIRE)) return;
#endif
    g_cp_mutex_lock(&g_cpool_overlap.lock);
    while (!g_cpool_overlap.copied) {
        g_cp_cond_wait(&g_cpool_overlap.cv, &g_cpool_overlap.lock);
    }
    g_cp_mutex_unlock(&g_cpool_overlap.lock);
}

static void g_cpool_overlap_release(void) {
    g_in_goose = 0;
    if (g_cpool_overlap.initialized) {
        g_cp_mutex_lock(&g_cpool_overlap.lock);
#if defined(_MSC_VER) && !defined(__clang__)
        InterlockedExchange((volatile long *)&g_cpool_overlap.copied, 1);
#else
        __atomic_store_n(&g_cpool_overlap.copied, 1, __ATOMIC_RELEASE);
#endif
        if (!g_cpool_overlap.done) {
            g_cpool_overlap.failed = 1;
            g_cpool_overlap.done = 1;
        }
        g_cp_cond_broadcast(&g_cpool_overlap.cv);
        g_cp_mutex_unlock(&g_cpool_overlap.lock);
    }
    g_transfer_drop();
    g_region_pool_release();
}

static void g_cpool_overlap_entry(uint8_t *arg) {
    (void)arg;
    g_cpool_id = 1;
    g_stack_check_init();
    g_region_pool_begin(g_cpools[1].worker_regions);
    g_in_goose = 1;
    g_cpool_overlap.fn(0, g_cpool_overlap.ctx, g_cpool_overlap.out);
    g_in_goose = 0;
    g_cp_mutex_lock(&g_cpool_overlap.lock);
#if defined(_MSC_VER) && !defined(__clang__)
    InterlockedExchange((volatile long *)&g_cpool_overlap.copied, 1);
#else
    __atomic_store_n(&g_cpool_overlap.copied, 1, __ATOMIC_RELEASE);
#endif
    g_cpool_overlap.done = 1;
    g_cp_cond_broadcast(&g_cpool_overlap.cv);
    while (!g_cpool_overlap.release) {
        g_cp_cond_wait(&g_cpool_overlap.cv, &g_cpool_overlap.lock);
    }
    g_cp_mutex_unlock(&g_cpool_overlap.lock);
}

static void g_cpool_overlap_join_parked(void) {
    if (!g_cpool_overlap.initialized || !g_cpool_overlap.parked) return;
    int64_t tid = g_cpool_overlap.tid;
    g_cp_mutex_lock(&g_cpool_overlap.lock);
    g_cpool_overlap.release = 1;
    g_cp_cond_broadcast(&g_cpool_overlap.cv);
    g_cp_mutex_unlock(&g_cpool_overlap.lock);
    g_cpool_overlap.parked = 0;
    g_cpool_overlap.tid = -1;
    g_cpool_overlap.stash = NULL;
    g_cpool_overlap.stash_len = 0;
    if (tid >= 0) (void)gs_thread_wait(tid, NULL, NULL, "<overlap>", 0);
}

static void g_cpool_overlap_drop(void) {
    g_cpool_overlap.stash = NULL;
    g_cpool_overlap.stash_len = 0;
}

static uint8_t g_cpool_overlap_start(GOverlapWorkerFn fn, GRef ctx, size_t ctx_size, GRef out) {
    if (!g_cpools[0].initialized || g_cpool_overlap.active) return 0;
    if (!g_cpool_overlap.initialized) {
        g_cp_mutex_init(&g_cpool_overlap.lock);
        g_cp_cond_init(&g_cpool_overlap.cv);
        g_cpool_overlap.tid = -1;
        g_cpool_overlap.initialized = 1;
    }
    g_cpool_overlap_join_parked();
    g_cpool_overlap_drop();
    if (ctx_size > g_cpool_overlap.ctx_cap) {
        uint8_t *nb = (uint8_t *)realloc(g_cpool_overlap.ctx_buf, ctx_size);
        if (!nb) return 0;
        g_cpool_overlap.ctx_buf = nb;
        g_cpool_overlap.ctx_cap = ctx_size;
    }
    memcpy(g_cpool_overlap.ctx_buf, g_address(ctx), ctx_size);
    g_cpool_overlap.active = 1;
    g_cpool_overlap.copied = 0;
    g_cpool_overlap.done = 0;
    g_cpool_overlap.failed = 0;
    g_cpool_overlap.release = 0;
    g_cpool_overlap.parked = 1;
    g_cpool_overlap.fn = fn;
    g_cpool_overlap.ctx = g_ref(g_cpool_overlap.ctx_buf);
    g_cpool_overlap.out = out;
    int dummy = 0;
    g_cpool_overlap.tid = gs_thread_start(
        g_worker_run, g_cpool_overlap_release, g_cpool_overlap_entry,
        &dummy, (int64_t)sizeof dummy, 1);
    return 1;
}

static uint8_t g_cpool_overlap_wait(void) {
    if (!g_cpool_overlap.active) return 0;
    g_cp_mutex_lock(&g_cpool_overlap.lock);
    while (!g_cpool_overlap.done) {
        g_cp_cond_wait(&g_cpool_overlap.cv, &g_cpool_overlap.lock);
    }
    int failed = g_cpool_overlap.failed;
    g_cp_mutex_unlock(&g_cpool_overlap.lock);
    g_cpool_overlap.active = 0;
    if (failed) {
        int64_t tid = g_cpool_overlap.tid;
        g_cpool_overlap.parked = 0;
        g_cpool_overlap.tid = -1;
        if (tid >= 0) (void)gs_thread_wait(tid, NULL, NULL, "<overlap>", 0);
        return 0;
    }
    return 1;
}

static uint8_t g_cpool_overlap_stash(GSlice bytes) {
    g_cpool_overlap_drop();
    if (bytes.len <= 0) return 0;
    g_cpool_overlap.stash = g_address(bytes.base);
    g_cpool_overlap.stash_len = (size_t)bytes.len;
    return 1;
}

static uint8_t g_cpool_overlap_write(GSlice path) {
    if (!g_cpool_overlap.stash || g_cpool_overlap.stash_len == 0) return 0;
    GSlice d = { g_ref(g_cpool_overlap.stash), (int64_t)g_cpool_overlap.stash_len };
    uint8_t ok = g_os_write_file(path, d) ? 1 : 0;
    g_cpool_overlap_drop();
    return ok;
}

static uint8_t g_cpool_overlap_take(GRef dst) {
    if (!g_cpool_overlap.stash || g_cpool_overlap.stash_len == 0) return 0;
    int64_t n = (int64_t)g_cpool_overlap.stash_len;
    g_reserve(dst, 3, -1, 0, 1, n);
    g_set_len(dst, 3, -1, 0, n);
    GArray a;
    memcpy(&a, g_address(dst), sizeof a);
    memcpy(a.data, g_cpool_overlap.stash, (size_t)n);
    g_cpool_overlap_drop();
    return 1;
}

#endif
