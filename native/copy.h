#ifndef G_COPY_H
#define G_COPY_H
#include <stddef.h>
#include <string.h>

/* Goose #619. On Windows Server 2025, resuming a data-stack commit
   fault inside the CRT can lose the high halves of AVX registers. Read
   each destination page before entering the CRT. Reads preserve overlap
   and also cover pages discarded by trim_memory. */
#ifdef _WIN32
static inline void g_touch_pages(void *dst, size_t n) {
    if (n <= 32) return;
    volatile unsigned char *p = (volatile unsigned char *)dst;
    while (n > 4096) {
        (void)*p;
        p += 4096;
        n -= 4096;
    }
    (void)*p;
    (void)p[n - 1];
}
static inline void *g_copy_bytes(void *dst, const void *src, size_t n) {
    g_touch_pages(dst, n);
    return memcpy(dst, src, n);
}
static inline void *g_move_bytes(void *dst, const void *src, size_t n) {
    g_touch_pages(dst, n);
    return memmove(dst, src, n);
}
static inline void *g_fill_bytes(void *dst, int value, size_t n) {
    if (value) g_touch_pages(dst, n);
    return memset(dst, value, n);
}
#else
#define g_copy_bytes memcpy
#define g_move_bytes memmove
#define g_fill_bytes memset
#endif
#endif
