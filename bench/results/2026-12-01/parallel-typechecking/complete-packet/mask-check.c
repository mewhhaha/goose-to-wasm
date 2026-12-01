#include <emmintrin.h>
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
static unsigned node_change_mask(const uint8_t *old, const uint8_t *row) {
    unsigned equal = 0;
    for (unsigned part = 0; part < 4; ++part) {
        __m128i a = _mm_loadu_si128((const __m128i_u *)(old + 16 * part));
        __m128i b = _mm_loadu_si128((const __m128i_u *)(row + 16 * part));
        equal |= (unsigned)_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(a, b))) << (4 * part);
    }
    const unsigned changed = equal ^ 0xffffu;
    return ((changed & 3u) != 0) | (((changed & 12u) != 0) << 1) | ((changed >> 2) & 0x3ffcu);
}

int main(void) {
    for (unsigned changed = 0; changed < 65536; ++changed) {
        uint32_t old[16] = {0}, row[16] = {0};
        unsigned expected = 0;
        for (unsigned word = 0; word < 16; ++word) {
            if (!(changed & (1u << word))) continue;
            row[word] = 0x80000000u;
            unsigned field = word < 4 ? word / 2 : word - 2;
            expected |= 1u << field;
        }
        assert(node_change_mask((const uint8_t *)old, (const uint8_t *)row) == expected);
    }
    puts("65536 changed-word masks matched");
}
