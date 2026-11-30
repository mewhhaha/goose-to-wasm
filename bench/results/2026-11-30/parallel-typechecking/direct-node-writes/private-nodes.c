/* Mutable node pages belong to the coordinator while the worker reads the
   frozen node prefix. Original addresses remain the logical row identities. */
enum { OVERLAY_PAGE = 4096 };
static uintptr_t node_overlay_base;
static size_t node_overlay_bytes, node_overlay_count;
static unsigned char *node_overlay_data, *node_overlay_marked;
static int node_overlay_audit;

static GS_INLINE unsigned char *node_overlay_read(GRef ref) {
    uintptr_t offset = (uintptr_t)ref - node_overlay_base;
    if (__builtin_expect(offset < node_overlay_bytes, 0) &&
        node_overlay_marked[offset / OVERLAY_PAGE]) {
        return node_overlay_data + offset;
    }
    return g_ptr(ref);
}

static GS_INLINE unsigned char *node_overlay_write(GRef ref) {
    uintptr_t offset = (uintptr_t)ref - node_overlay_base;
    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        size_t page = offset / OVERLAY_PAGE;
        if (!node_overlay_marked[page]) {
            size_t first = page * OVERLAY_PAGE;
            memcpy(node_overlay_data + first, (const void *)(node_overlay_base + first), OVERLAY_PAGE);
            node_overlay_marked[page] = 1;
            node_overlay_count++;
        }
        return node_overlay_data + offset;
    }
    return g_ptr(ref);
}
