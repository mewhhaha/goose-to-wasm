/* Only the data movement changes. Each copy owns a disjoint destination
   and is joined before the worker mappings can observe it. */
#if defined(__x86_64__) || defined(__i386__)
#include <immintrin.h>
#endif

static int snapshot_first_mode, snapshot_later_mode;

static int snapshot_copy_option(const char *side, int64_t *jobs) {
    const char *lanes = getenv("GOOSE_SNAPSHOT_COPY_LANES");
    if (lanes && lanes[0] >= '1' && lanes[0] <= '8' && !lanes[1]) {
        int64_t count = lanes[0] - '0';
        if (*jobs > count) *jobs = count;
    }
#if defined(__x86_64__) || defined(__i386__)
    const char *mode = getenv("GOOSE_SNAPSHOT_STREAM_STORES");
    if (mode && (!strcmp(mode, side) || !strcmp(mode, "both")) &&
        __builtin_cpu_supports("avx2")) return 1;
#else
    (void)side;
#endif
    return 0;
}

#if defined(__x86_64__) || defined(__i386__)
__attribute__((target("avx2")))
static void snapshot_avx2_copy(uint8_t *restrict dest, const uint8_t *restrict src, size_t bytes) {
    for (size_t at = 0; at < bytes; at += 128) {
        const __m256i *input = (const __m256i *)(src + at);
        __m256i *output = (__m256i *)(dest + at);
        __m256i a = _mm256_loadu_si256(input);
        __m256i b = _mm256_loadu_si256(input + 1);
        __m256i c = _mm256_loadu_si256(input + 2);
        __m256i d = _mm256_loadu_si256(input + 3);
        _mm256_stream_si256(output, a);
        _mm256_stream_si256(output + 1, b);
        _mm256_stream_si256(output + 2, c);
        _mm256_stream_si256(output + 3, d);
    }
    _mm_sfence();
}
#endif

static inline void snapshot_copy(int mode, uint8_t *dest, const uint8_t *src, size_t bytes) {
#if defined(__x86_64__) || defined(__i386__)
    if (mode && bytes >= 65536 && bytes % 128 == 0 && (uintptr_t)dest % 32 == 0) {
        snapshot_avx2_copy(dest, src, bytes);
        return;
    }
#else
    (void)mode;
#endif
    memcpy(dest, src, bytes);
}
