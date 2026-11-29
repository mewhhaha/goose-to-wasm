/* Compress complete SHA-256 blocks. Padding and hex encoding stay in Goose. */
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#include <cpuid.h>
__attribute__((target("sha,ssse3,sse4.1")))
static void g_sha256_blocks_x86(const uint8_t *data, size_t len, uint32_t *h, const uint32_t *k) {
    __m128i abcd = _mm_loadu_si128((const __m128i *)h);
    __m128i efgh = _mm_loadu_si128((const __m128i *)(h + 4));
    __m128i tmp = _mm_shuffle_epi32(abcd, 0xb1);
    efgh = _mm_shuffle_epi32(efgh, 0x1b);
    __m128i abef = _mm_alignr_epi8(tmp, efgh, 8);
    __m128i cdgh = _mm_blend_epi16(efgh, tmp, 0xf0);
    const __m128i swap = _mm_setr_epi8(3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12);
    for (size_t pos = 0; pos < len; pos += 64) {
        __m128i a = abef, c = cdgh, w[4];
        for (int group = 0; group < 16; group++) {
            int i = group & 3;
            if (group < 4) {
                w[i] = _mm_shuffle_epi8(_mm_loadu_si128((const __m128i *)(data + pos + i * 16)), swap);
            } else {
                tmp = _mm_sha256msg1_epu32(w[i], w[(i+1)&3]);
                tmp = _mm_add_epi32(tmp, _mm_alignr_epi8(w[(i+3)&3], w[(i+2)&3], 4));
                w[i] = _mm_sha256msg2_epu32(tmp, w[(i+3)&3]);
            }
            tmp = _mm_add_epi32(w[i], _mm_loadu_si128((const __m128i *)(k + group * 4)));
            c = _mm_sha256rnds2_epu32(c, a, tmp);
            a = _mm_sha256rnds2_epu32(a, c, _mm_shuffle_epi32(tmp, 0x0e));
        }
        abef = _mm_add_epi32(abef, a);
        cdgh = _mm_add_epi32(cdgh, c);
    }
    tmp = _mm_shuffle_epi32(abef, 0x1b);
    cdgh = _mm_shuffle_epi32(cdgh, 0xb1);
    _mm_storeu_si128((__m128i *)h, _mm_blend_epi16(tmp, cdgh, 0xf0));
    _mm_storeu_si128((__m128i *)(h + 4), _mm_alignr_epi8(cdgh, tmp, 8));
}
#endif
static int g_sha256_blocks(GSlice data, GSlice state, GSlice constants) {
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    unsigned int a1, b1, c1, d1, a7, b7, c7, d7;
    if (state.len == 8 && constants.len == 64 && data.len > 0 && data.len % 64 == 0 &&
        __get_cpuid(1, &a1, &b1, &c1, &d1) && (c1 & (1u << 9)) && (c1 & (1u << 19)) &&
        __get_cpuid_count(7, 0, &a7, &b7, &c7, &d7) && (b7 & (1u << 29))) {
        g_sha256_blocks_x86(g_address(data.base), (size_t)data.len, (uint32_t *)g_address(state.base), (const uint32_t *)g_address(constants.base));
        return 1;
    }
#endif
    return 0;
}
