/* References retain the parsed address. First writes copy one page into
   checked storage, while reads of clean pages use the immutable parse image. */
static uintptr_t g_checked_origin, g_checked_bytes;
static unsigned g_checked_shift;
static uint8_t *g_checked_data, *g_checked_live;
static bool g_checked_eager;
static size_t g_checked_touched;

static GS_NOINLINE uint8_t *g_checked_materialize(size_t offset) {
    const size_t page = offset >> g_checked_shift;
    if (!g_checked_live[page]) {
        const size_t start = page << g_checked_shift;
        memcpy(g_checked_data + start, (const void *)(g_checked_origin + start),
               (size_t)1 << g_checked_shift);
        g_checked_live[page] = 1;
        g_checked_touched++;
    }
    return g_checked_data + offset;
}

static GS_INLINE unsigned char *g_ptr(GRef ref) {
    const uintptr_t offset = (uintptr_t)ref - g_checked_origin;
    if (__builtin_expect(offset < g_checked_bytes, 0)) {
        if (g_checked_live[offset >> g_checked_shift]) return g_checked_data + offset;
        if (g_checked_eager) return g_checked_materialize(offset);
    }
    return (uint8_t *)(uintptr_t)ref;
}

static GS_INLINE unsigned char *g_address(GRef ref) {
    if (__builtin_expect(!ref, 0)) g_panic("null reference");
    return g_ptr(ref);
}

static GS_INLINE unsigned char *g_checked_write(GRef ref) {
    if (__builtin_expect(!ref, 0)) g_panic("null reference");
    const uintptr_t offset = (uintptr_t)ref - g_checked_origin;
    if (__builtin_expect(offset < g_checked_bytes, 0)) {
        if (g_checked_live[offset >> g_checked_shift]) return g_checked_data + offset;
        return g_checked_materialize(offset);
    }
    return (uint8_t *)(uintptr_t)ref;
}

static size_t g_checked_extent(GRef address, size_t count) {
    if (!g_checked_bytes) return count;
    const uintptr_t offset = (uintptr_t)address - g_checked_origin;
    if (offset >= g_checked_bytes) {
        if (address < g_checked_origin && count > g_checked_origin-address)
            return g_checked_origin-address;
        return count;
    }
    const size_t page = (size_t)1 << g_checked_shift;
    const size_t left = page - (offset & (page - 1));
    return count < left ? count : left;
}

static int g_checked_compare(GRef source, const uint8_t *expected, size_t count) {
    while (count) {
        const size_t span = g_checked_extent(source, count);
        if (memcmp(g_ptr(source), expected, span)) return 1;
        source += span;
        expected += span;
        count -= span;
    }
    return 0;
}

static void g_checked_patch(GRef address, const uint8_t *patch, const uint8_t *live, size_t count) {
    while (count) {
        const size_t span = g_checked_extent(address, count);
        uint8_t *dest = g_checked_write(address);
        if (live) {
            for (size_t i = 0; i < span; ++i) dest[i] = live[i] ^ patch[i];
            live += span;
        } else memcpy(dest, patch, span);
        address += span;
        patch += span;
        count -= span;
    }
}
