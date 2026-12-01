typedef struct {
    const InheritedHole *hole;
    size_t first, end;
} HybridShard;

static HybridShard hybrid_shards[256];
static size_t hybrid_shard_count;

static bool build_hybrid_shards(void) {
    const size_t shard_pages = ((size_t)2 << 20) / native_page;
    hybrid_shard_count = 0;
    if (!shard_pages) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        if (!h->populated) continue;
        size_t pages = h->bytes / native_page;
        for (size_t first = 0; first < pages; first += shard_pages) {
            size_t end = first + shard_pages;
            if (end > pages) end = pages;
            if (!memchr(h->keep + first, 1, end - first)) continue;
            if (hybrid_shard_count == sizeof hybrid_shards / sizeof *hybrid_shards)
                return false;
            hybrid_shards[hybrid_shard_count++] = (HybridShard){h, first, end};
        }
    }
    return hybrid_shard_count > 1;
}

static void *copy_hybrid_shards(void *unused) {
    (void)unused;
    for (;;) {
        size_t index = __atomic_fetch_add(&hybrid_next, 1, __ATOMIC_RELAXED);
        if (index >= hybrid_shard_count) return NULL;
        const HybridShard *part = &hybrid_shards[index];
        copy_hybrid_range(part->hole, part->first, part->end);
    }
}
