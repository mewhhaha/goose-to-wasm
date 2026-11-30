/* Export the descendant's body packet, retaining complete-worker ID translation. */
typedef struct {
    int64_t cut[DELTA_TABLES];
    BodyTail tails[DELTA_TABLES];
    uint64_t ready_ns;
} BuildPacketMeta;

static DeltaHeader *build_packet;
static BuildPacketMeta *build_meta;
static OwnedMap build_prefix_maps[O_COUNT];
static int64_t build_prefix_length[O_COUNT];
static bool build_share, build_compare_nodes;
static uint8_t *build_node_tags;
static size_t build_tags_written;

static void create_build_packet(void) {
    build_share = getenv("GOOSE_NATIVE_BUILD_SHARE") != NULL;
    if (!build_share) return;
    build_compare_nodes = getenv("GOOSE_NATIVE_BUILD_COMPARE_NODES") != NULL;
    if (build_compare_nodes) {
        build_node_tags = mmap(NULL, DELTA_LIMIT / sizeof(LiveNode), PROT_READ | PROT_WRITE,
                               MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(build_node_tags != MAP_FAILED);
    }
    build_meta = mmap(NULL, sizeof *build_meta, PROT_READ | PROT_WRITE,
                      MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    build_packet = mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE,
                        MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(build_packet != MAP_FAILED && build_meta != MAP_FAILED);
    if (getenv("GOOSE_DELTA_SHARE_TAILS")) {
        delta_prepared_tail_fd = memfd_create("goose-build-publication", MFD_CLOEXEC);
        SPARSE_REQUIRE(delta_prepared_tail_fd >= 0);
    }
}

static void keep_build_prefix_maps(GRef p, GRef c) {
    if (!build_share) return;
    for (int domain = 0; domain < O_COUNT; ++domain) {
        build_prefix_maps[domain] = native_maps[domain];
        native_maps[domain].alias = NULL;
        build_prefix_length[domain] = domain == O_FLOW ?
            OWN_FLOW_CLOCK((DeltaChecker *)g_address(c)) + 1 : owner_table(p, c, own_table[domain]).len;
    }
}

static int64_t build_prefix_id(int domain, int64_t id) {
    const OwnedMap *map = &build_prefix_maps[domain];
    if (id < 0 || !map->alias || id >= map->wlen) return -1;
    int64_t translated = id < map->first ? id : map->alias[id - map->first];
    return translated >= 0 && translated < build_prefix_length[domain] ? translated : -1;
}

static void note_build_node_rows(const unsigned char *data, size_t size) {
    SPARSE_REQUIRE(size % sizeof(LiveNode) == 0);
    for (size_t i = 0; i < size; i += sizeof(LiveNode)) {
        LiveNode node;
        memcpy(&node, data + i, sizeof node);
        SPARSE_REQUIRE(build_tags_written < DELTA_LIMIT / sizeof node);
        build_node_tags[build_tags_written++] = live_node_tags(&node);
    }
}

static bool rebase_build_node(LiveNode *node, uint8_t tags) {
    uint8_t *data = (uint8_t *)node;
    for (size_t f = 0; f < LF_COUNT; ++f) {
        const size_t offset = live_fields[f].offset;
        const size_t width = live_fields[f].width;
        int domain = live_fields[f].domain;
        if (f == LF_INTEGER && (tags & TAG_QUALIFIER)) domain = O_TOKENS;
        if (f == LF_SYMBOL && (tags & TAG_NODE_SYMBOL)) domain = O_NODES;
        if (f == LF_AUX && (tags & TAG_TYPE_AUX)) domain = O_TYPES;
        if (f == LF_SCOPE && (tags & TAG_MEMBER_NAMESPACE)) domain = O_TOKENS;
        if (domain < 0) continue;
        int64_t id = width == 8 ? cell64(data, offset) : cell32(data, offset);
        if (id < 0) continue;
        if (id >= build_meta->cut[own_table[domain]]) return false;
        int64_t canonical = build_prefix_id(domain, id);
        if (canonical < 0 || (width == 4 && canonical > INT32_MAX)) return false;
        if (width == 8) live_set_word(data, offset, canonical);
        else state_put32(data, offset, canonical);
    }
    return true;
}

static bool inspect_build_packet(GRef p, GRef c, uint64_t demanded) {
    if (!build_share) return true;
    if (__atomic_load_n(&build_packet->valid, __ATOMIC_ACQUIRE) != 1) return false;
    const unsigned char *data = (const unsigned char *)build_packet;
    uint64_t length = build_packet->size;
    size_t cursor = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    if (length < cursor || length > DELTA_LIMIT) return false;
    uint64_t ranges = 0, tails = 0;
    uint64_t addressed = 0, moved = 0, missing = 0, node_records = 0;
    uint64_t node_equal = 0, node_different = 0, node_unmapped = 0;
    uint64_t changed[LF_COUNT] = {0};
    const OwnerRows ordered_nodes = owner_table(p, c, T_P_nodes);
    unsigned char page_byte;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        DeltaTable header;
        if (length - cursor < sizeof header) return false;
        memcpy(&header, data + cursor, sizeof header);
        cursor += sizeof header;
        const int64_t cut = build_meta->cut[table];
        if (header.count < 0 || header.width < 0 || cut < 0 ||
            (header.count > 0 && (header.width == 0 ||
             (uint64_t)header.count > UINT64_MAX / (uint64_t)header.width)))
            return false;
        uint64_t row_bytes = (uint64_t)header.count * (uint64_t)header.width;
        const BodyTail *file = &build_meta->tails[table];
        if (header.shared_tail) {
            if (delta_prepared_tail_fd < 0 || header.shared_tail > file->capacity ||
                file->first > row_bytes || header.shared_tail != row_bytes - file->first ||
                file->offset > INT64_MAX - header.shared_tail ||
                !delta_pread(delta_prepared_tail_fd, &page_byte, sizeof page_byte,
                             (off_t)(file->offset + header.shared_tail - 1)))
                return false;
        }
        tails += header.shared_tail;
        uint64_t last = 0;
        for (uint64_t i = 0; i < header.ranges; ++i) {
            DeltaRange record;
            if (length - cursor < sizeof record) return false;
            memcpy(&record, data + cursor, sizeof record);
            cursor += sizeof record;
            if (record.offset < last || record.offset > row_bytes ||
                record.size > row_bytes - record.offset || record.size > length - cursor)
                return false;
            last = record.offset + record.size;
            const unsigned char *rows = data + cursor;
            cursor += record.size;
            ranges++;
            if (table != T_P_nodes) continue;
            if (header.width != 64 || record.offset % 64 || record.size % 64) return false;
            const int64_t start = (int64_t)(record.offset / 64), end = (int64_t)(last / 64);
            const uint64_t first_tag = node_records;
            node_records += record.size / 64;
            if (build_compare_nodes && node_records > DELTA_LIMIT / sizeof(LiveNode)) return false;
            for (int64_t node = start; node < cut && node < end; ++node) {
                int64_t canonical = build_prefix_id(O_NODES, node);
                if (canonical < 0 || canonical >= ordered_nodes.len) {
                    missing++;
                    continue;
                }
                addressed++;
                moved += canonical != node;
                if (!build_compare_nodes) continue;
                LiveNode view;
                memcpy(&view, rows + (size_t)(node - start) * 64, sizeof view);
                if (!rebase_build_node(&view, build_node_tags[first_tag + node - start])) {
                    node_unmapped++;
                    continue;
                }
                const uint8_t *expected = owner_row(ordered_nodes, canonical, 64);
                if (!memcmp(&view, expected, sizeof view)) {
                    node_equal++;
                    continue;
                }
                node_different++;
                const uint8_t *rebased = (const uint8_t *)&view;
                for (size_t f = 0; f < LF_COUNT; ++f) {
                    const size_t at = live_fields[f].offset;
                    if (memcmp(rebased + at, expected + at, live_fields[f].width)) changed[f]++;
                }
                if (node_different <= 8)
                    fprintf(stderr, "LIVE_BUILD_PREFIX_DIFFERENCE %" PRId64 " %" PRId64
                            " %" PRId32 " %" PRId32 "\n", node, canonical, view.kind, view.token);
            }
        }
    }
    if (cursor != length || ranges != build_packet->ranges || tails != build_packet->shared_bytes)
        return false;
    fprintf(stderr, "LIVE_BUILD_SHARED_READ %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRId64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            length, ranges, tails, (int64_t)(build_meta->ready_ns - demanded),
            node_records, addressed, moved, missing);
    if (build_compare_nodes) {
        fprintf(stderr, "LIVE_BUILD_PREFIX_COMPARE %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                node_equal, node_different, node_unmapped);
        for (size_t f = 0; f < LF_COUNT; ++f)
            if (changed[f]) fprintf(stderr, "LIVE_BUILD_PREFIX_FIELD %zu %" PRIu64 "\n", f, changed[f]);
    }
    // A translated inherited row also needs a canonical slot in the
    // coordinator's installed stage-two state.
    for (int domain = 0; domain < O_COUNT; ++domain) {
        if (!carry_domain(domain) || domain == O_FLOW) continue;
        const int64_t cut = build_meta->cut[own_table[domain]];
        int64_t mapped = 0, reordered = 0;
        for (int64_t id = 0; id < cut; ++id) {
            const int64_t canonical = build_prefix_id(domain, id);
            if (canonical < 0) continue;
            mapped++;
            reordered += id != canonical;
        }
        fprintf(stderr, "LIVE_BUILD_SHARED_MAP %d %" PRId64 " %" PRId64
                " %" PRId64 "\n", domain, cut, mapped, reordered);
    }
    return true;
}
