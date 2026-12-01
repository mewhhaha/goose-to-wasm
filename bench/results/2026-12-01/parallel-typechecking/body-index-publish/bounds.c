typedef struct {
    int64_t *max_prefix;
    size_t count;
} IndexBounds;

static IndexBounds node_bounds, symbol_bounds;

/* Keep the high-water mark by worker ordinal. Aliases can point
   backwards, so the last mapped row alone is insufficient. */
static int64_t index_tail_bound(const OwnedMap *map, int bias, int64_t end, IndexBounds *bounds) {
    SPARSE_REQUIRE(map->wlen >= map->first);
    const int64_t worker_first = map->first + bias;
    if (end <= worker_first) return end;
    const int64_t worker_limit = map->wlen + bias;
    const int64_t mapped_end = end < worker_limit ? end : worker_limit;
    if (mapped_end == worker_first) return end;
    const size_t count = (size_t)(map->wlen - map->first);
    if (!bounds->max_prefix) {
        bounds->max_prefix = malloc(count * sizeof *bounds->max_prefix);
        SPARSE_REQUIRE(bounds->max_prefix);
        bounds->count = count;
        int64_t high = map->first - 1;
        for (size_t i = 0; i < count; ++i) {
            if (map->alias[i] > high) high = map->alias[i];
            bounds->max_prefix[i] = high;
        }
    }
    const size_t at = (size_t)(mapped_end - worker_first - 1);
    SPARSE_REQUIRE(at < bounds->count);
    const int64_t high = bounds->max_prefix[at] + bias + 1;
    return end > worker_limit && end > high ? end : high;
}

static void clear_index_bounds(void) {
    free(node_bounds.max_prefix);
    free(symbol_bounds.max_prefix);
    node_bounds = symbol_bounds = (IndexBounds){0};
}

typedef struct {
    uint8_t bytes[20];
} EmptyListHead;

/* Lay down the ordinary defaults directly in the reserved canonical tail. */
static bool fill_index_tail(const PlainPlan *plan, uint8_t *empty) {
    if (plan->table != T_C_node_nonnegative &&
        plan->table != T_C_effect_lists && plan->table != T_C_return_root_lists)
        return false;
    const size_t count = (size_t)(plan->size - plan->prior);
    uint8_t *start = plan->out.data + (size_t)plan->prior * (size_t)plan->out.width;
    if (plan->table == T_C_node_nonnegative) {
        SPARSE_REQUIRE(plan->out.width == 8);
        const int64_t blank = cell64(empty, 0);
        for (size_t i = 0; i < count; ++i)
            memcpy(start + i * 8, &blank, sizeof blank);
    } else {
        SPARSE_REQUIRE(plan->out.width == 20);
        EmptyListHead blank;
        memcpy(&blank, empty, sizeof blank);
        for (size_t i = 0; i < count; ++i)
            memcpy(start + i * sizeof blank, &blank, sizeof blank);
    }
    return true;
}
