#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <assert.h>
#include <immintrin.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { CAPACITY = 64 };
static const uint64_t END = UINT64_MAX;

typedef struct { uint64_t function, scope; } Request;
typedef struct {
    _Alignas(64) _Atomic uint64_t request_id;
    _Alignas(64) _Atomic uint64_t reply_id;
    _Alignas(64) Request request[CAPACITY];
    _Alignas(64) uint64_t reply[CAPACITY];
    size_t count;
} Channel;

static Channel channel;

static void pin(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (pthread_setaffinity_np(pthread_self(), sizeof(set), &set) != 0) abort();
}

static uint64_t now_ns(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0) abort();
    return (uint64_t)value.tv_sec * UINT64_C(1000000000) + (uint64_t)value.tv_nsec;
}

static void *serve(void *cpu) {
    pin(*(const int *)cpu);
    uint64_t seen = 0;
    for (;;) {
        uint64_t id;
        while ((id = atomic_load_explicit(&channel.request_id, memory_order_acquire)) == seen)
            _mm_pause();
        if (id == END) return NULL;
        size_t count = channel.count;
        for (size_t i = 0; i < count; ++i)
            channel.reply[i] = channel.request[i].function + channel.request[i].scope;
        seen = id;
        atomic_store_explicit(&channel.reply_id, seen, memory_order_release);
    }
}

static uint64_t run(uint64_t rounds, uint64_t batch) {
    uint64_t checksum = 0;
    for (uint64_t j = 0; j < rounds; ++j) {
        const uint64_t id = atomic_load_explicit(&channel.request_id, memory_order_relaxed) + 1;
        for (uint64_t i = 0; i < batch; ++i)
            channel.request[i] = (Request){.function = j, .scope = i};
        atomic_store_explicit(&channel.request_id, id, memory_order_release);
        while (atomic_load_explicit(&channel.reply_id, memory_order_acquire) != id) _mm_pause();
        for (uint64_t i = 0; i < batch; ++i)
            checksum += channel.reply[i];
    }
    return checksum;
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    int from = atoi(argv[1]);
    int to = atoi(argv[2]);
    int count = atoi(argv[3]);
    if (from < 0 || from >= CPU_SETSIZE || to < 0 || to >= CPU_SETSIZE ||
        from == to || count < 1 || count > CAPACITY) return 2;
    uint64_t batch = (uint64_t)count;
    uint64_t rounds = UINT64_C(1048576) / batch;
    channel.count = (size_t)batch;
    pin(from);
    pthread_t thread;
    if (pthread_create(&thread, NULL, serve, &to) != 0) return 1;
    run(4096, batch);
    uint64_t start = now_ns();
    uint64_t checksum = run(rounds, batch);
    uint64_t elapsed = now_ns() - start;
    atomic_store_explicit(&channel.request_id, END, memory_order_release);
    if (pthread_join(thread, NULL) != 0) return 1;
    assert(checksum == rounds * batch * (rounds + batch - 2) / 2);
    printf("{\"cpus\":[%d,%d],\"batch\":%d,\"rounds\":%" PRIu64
           ",\"elapsed_ns\":%" PRIu64 ",\"checksum\":%" PRIu64 "}\n", from, to, count, rounds, elapsed, checksum);
}
