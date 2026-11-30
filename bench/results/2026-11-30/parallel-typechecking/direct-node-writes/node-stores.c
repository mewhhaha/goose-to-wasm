/* A worker-private journal over the durable prefix of Program.nodes. */
enum { JOURNAL_NODE_WIDTH = 64 };
static uintptr_t node_journal_first, node_journal_limit;
static unsigned char *node_journal_old;
static uint64_t *node_journal_words;
static size_t node_journal_count;

static GS_INLINE unsigned char *node_write_ptr(GRef ref) {
    uintptr_t offset = (uintptr_t)ref - node_journal_first;
    if (__builtin_expect(offset < node_journal_limit, 0)) {
        size_t row = offset / JOURNAL_NODE_WIDTH;
        uint64_t bit = UINT64_C(1) << (row % 64);
        uint64_t *word = &node_journal_words[row / 64];
        if (!(*word & bit)) {
            memcpy(node_journal_old + row * JOURNAL_NODE_WIDTH,
                   (const void *)(node_journal_first + row * JOURNAL_NODE_WIDTH),
                   JOURNAL_NODE_WIDTH);
            *word |= bit;
            node_journal_count++;
        }
    }
    return g_ptr(ref);
}
