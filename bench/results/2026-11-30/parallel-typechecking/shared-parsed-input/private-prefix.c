/* Preserve the parsed input once, with private copies of mutable arenas.
   Move the worker's mappings to their original addresses after the fork. */
typedef struct {
    unsigned char *base, *copy;
    size_t length;
} PrivatePrefix;

enum { PRIVATE_PREFIX_MAX = 12 };
static PrivatePrefix private_prefix[PRIVATE_PREFIX_MAX];
static size_t private_prefix_count, private_prefix_bytes;
static uint64_t private_prefix_prepare_ns, private_prefix_parent_ns;

static size_t private_parsed_extent(const GArray *array) {
    GRegion *region = array->region;
    if (!region || !region->base || !array->len) return 0;
    SPARSE_REQUIRE(region->width > 0 && array->len > 0);
    SPARSE_REQUIRE(array->data == region->base && region->entry == region->base);
    size_t width = (size_t)region->width, count = (size_t)array->len;
    size_t page = (size_t)gs_page_size;
    SPARSE_REQUIRE(region->usable / width >= count && page > 0 && !(page & (page - 1)));
    size_t logical = count * width;
    size_t allocated = (size_t)(region->stack.top - region->base);
    SPARSE_REQUIRE(logical <= allocated && allocated <= region->usable);
    return (allocated + page - 1) & ~(page - 1);
}

static void private_parsed_prepare(GRef program) {
    const char *mode = getenv("GOOSE_NATIVE_PRIVATE_PARSE_REGIONS");
    if (!mode) return;
    const DeltaProgram *p = (const DeltaProgram *)g_address(program);
    bool inventory = !strcmp(mode, "inventory");
    bool nodes_only = !strcmp(mode, "nodes");
    SPARSE_REQUIRE(inventory || nodes_only || !strcmp(mode, "mutable"));
    const size_t mutable[] = {T_P_nodes, T_P_types, T_P_node_extra_slots, T_P_node_extra_direct,
                              T_P_node_extras, T_P_symbols, T_P_type_links, T_P_type_buckets,
                              T_P_type_properties, T_P_enum_fixed_cache};
    uint64_t start = delta_ns();
    for (size_t i = 0; i < sizeof mutable / sizeof *mutable; i++) {
        size_t table = mutable[i];
        if (nodes_only && table != T_P_nodes) continue;
        GArray array = sparse_array(p, NULL, table);
        size_t length = private_parsed_extent(&array);
        if (inventory) {
            fprintf(stderr, "NATIVE_PARSE_REGION %zu %" PRId64 " %" PRId64 " %zu\n",
                    table, array.len, array.region ? array.region->width : 0, length);
            continue;
        }
        if (!length) continue;
        SPARSE_REQUIRE(private_prefix_count < PRIVATE_PREFIX_MAX);
        unsigned char *copy = mmap(NULL, length, PROT_READ | PROT_WRITE,
                                   MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED);
        memcpy(copy, array.data, length);
        SPARSE_REQUIRE(madvise(array.data, length, MADV_DONTFORK) == 0);
        private_prefix[private_prefix_count++] = (PrivatePrefix){array.data, copy, length};
        private_prefix_bytes += length;
    }
    private_prefix_prepare_ns = delta_ns() - start;
}

static void private_parsed_after_fork(bool worker) {
    if (!private_prefix_count) return;
    uint64_t start = delta_ns();
    for (size_t i = 0; i < private_prefix_count; i++) {
        PrivatePrefix item = private_prefix[i];
        if (worker) {
            SPARSE_REQUIRE(mremap(item.copy, item.length, item.length,
                                  MREMAP_MAYMOVE | MREMAP_FIXED, item.base) == item.base);
        } else {
            SPARSE_REQUIRE(munmap(item.copy, item.length) == 0);
            SPARSE_REQUIRE(madvise(item.base, item.length, MADV_DOFORK) == 0);
        }
    }
    if (!worker) private_prefix_parent_ns = delta_ns() - start;
}

static void private_parsed_report(void) {
    if (private_prefix_count) {
        fprintf(stderr, "NATIVE_PRIVATE_PARSE %" PRIu64 " %" PRIu64 " %zu %zu\n",
                private_prefix_prepare_ns, private_prefix_parent_ns,
                private_prefix_bytes, private_prefix_count);
    }
}
