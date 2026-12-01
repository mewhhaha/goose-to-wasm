/* Included beside the generated checker array helpers, after GArray. A bit
 * marks a worker-local row that has been initialized. The inherited prefix
 * and its tracked writes retain their ordinary addresses and bytes. */
enum { HEAD_WIDTH = 20 };
static const struct __attribute__((packed)) {
    int64_t first, last;
    int32_t count;
} empty_head = {-1, -1, 0};

typedef struct {
    unsigned char *header;
    int64_t first;
    uint64_t *bits;
    size_t words;
    uint32_t *written;
    size_t count, capacity;
} WorkerHeads;

static WorkerHeads worker_heads[2];

static GS_INLINE WorkerHeads *find_worker_heads(GRef r) {
    unsigned char *header = g_ptr(r);
    if (header == worker_heads[0].header) return &worker_heads[0];
    if (header == worker_heads[1].header) return &worker_heads[1];
    return NULL;
}

static void grow_worker_heads(WorkerHeads *heads, int64_t len) {
    if (len <= heads->first || len - 1 > UINT32_MAX) g_panic("worker head length");
    size_t words = ((size_t)(len - heads->first) + 63) / 64;
    if (words <= heads->words) return;
    if (words < 2 * heads->words) words = 2 * heads->words;
    uint64_t *bits = realloc(heads->bits, words * sizeof *bits);
    if (!bits) g_panic("worker head bitmap");
    memset(bits + heads->words, 0, (words - heads->words) * sizeof *bits);
    heads->bits = bits;
    heads->words = words;
}

static void mark_worker_head(WorkerHeads *heads, uint32_t index, size_t word, uint64_t bit,
                             GRef row) {
    if (heads->count == heads->capacity) {
        size_t capacity = heads->capacity ? 2 * heads->capacity : 256;
        uint32_t *written = realloc(heads->written, capacity * sizeof *written);
        if (!written) g_panic("worker head writes");
        heads->written = written;
        heads->capacity = capacity;
    }
    heads->bits[word] |= bit;
    heads->written[heads->count++] = index;
    memcpy(g_ptr(row), &empty_head, sizeof empty_head);
}

static GS_INLINE GRef worker_head_access(GRef r, int64_t index, GRef dense, bool write) {
    WorkerHeads *heads = find_worker_heads(r);
    if (!heads || index < heads->first) return dense;
    size_t relative = (size_t)(index - heads->first);
    size_t word = relative / 64;
    uint64_t bit = UINT64_C(1) << (relative % 64);
    if (word >= heads->words) g_panic("untracked worker head");
    if (heads->bits[word] & bit) return dense;
    if (!write) return (GRef)(uintptr_t)&empty_head;
    mark_worker_head(heads, (uint32_t)index, word, bit, dense);
    return dense;
}

static GS_INLINE GRef worker_head_at(GRef r, int kind, int64_t fixed, int prefix,
                                   int64_t width, int64_t index, int allow_end,
                                   const char *file, int line, bool write) {
    GRef dense = g_element_at_nn(r, kind, fixed, prefix, width, index, allow_end, file, line);
    return worker_head_access(r, index, dense, write);
}

static GS_INLINE GRef worker_head_unchecked(GRef r, int kind, int64_t fixed, int prefix,
                                          int64_t width, int64_t index, bool write) {
    GRef dense = g_element_unchecked_nn(r, kind, fixed, prefix, width, index);
    return worker_head_access(r, index, dense, write);
}

static bool extend_worker_heads(GRef r, int64_t len) {
    WorkerHeads *heads = find_worker_heads(r);
    if (!heads) return false;
    if (len > g_len_nn(r, 3, -1, 0)) {
        grow_worker_heads(heads, len);
        g_reserve(r, 3, -1, 0, HEAD_WIDTH, len);
        g_set_len(r, 3, -1, 0, len);
    }
    return true;
}
