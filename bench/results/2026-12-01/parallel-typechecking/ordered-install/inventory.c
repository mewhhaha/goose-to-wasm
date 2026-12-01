static bool direct_inventory_active;
static OwnerRows inventory_before[DELTA_TABLES];
static DeltaProgram inventory_program;
static DeltaChecker inventory_checker;

static const char *const inventory_table_names[] = {
TABLE_NAMES
};
_Static_assert(DELTA_COUNT(inventory_table_names) == DELTA_TABLES, "inventory names");

static void direct_inventory_begin(GRef p, GRef c) {
    direct_inventory_active = true;
    inventory_program = *(const DeltaProgram *)g_address(p);
    inventory_checker = *(const DeltaChecker *)g_address(c);
    for (int table = 0; table < DELTA_TABLES; ++table) {
        OwnerRows now = owner_table(p, c, table);
        inventory_before[table] = now;
        size_t bytes = (size_t)now.len * (size_t)now.width;
        if (!bytes) continue;
        uint8_t *copy = malloc(bytes);
        SPARSE_REQUIRE(copy);
        memcpy(copy, now.data, bytes);
        inventory_before[table].data = copy;
    }
}

static bool direct_packet_table(int table, DeltaTable *info, size_t *at) {
    const size_t start = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    const size_t end = build_packet->size;
    const uint64_t slot = build_meta->table_offset[table];
    if (slot < start || slot > end || end - slot < sizeof *info) return false;
    memcpy(info, (const uint8_t *)build_packet + slot, sizeof *info);
    *at = (size_t)slot + sizeof *info;
    return info->count >= 0 && info->width >= 0 && info->width <= 256;
}

static void direct_inventory_report(GRef p, GRef c) {
    direct_inventory_active = false;
    const DeltaProgram *current_Program = (const DeltaProgram *)g_address(p);
    const DeltaChecker *current_Checker = (const DeltaChecker *)g_address(c);
    const DeltaProgram *previous_Program = &inventory_program;
    const DeltaChecker *previous_Checker = &inventory_checker;
    for (int table = 0; table < DELTA_TABLES; ++table) {
        OwnerRows before = inventory_before[table], after = owner_table(p, c, table);
        const int64_t common = before.len < after.len ? before.len : after.len;
        SPARSE_REQUIRE(!common || before.width == after.width);
        int64_t changed = 0, first = -1;
        size_t field[256] = {0};
        for (int64_t row = 0; row < common; ++row) {
            const uint8_t *a = owner_row(before, row, before.width);
            const uint8_t *b = owner_row(after, row, after.width);
            if (!memcmp(a, b, (size_t)after.width)) continue;
            if (first < 0) first = row;
            ++changed;
            SPARSE_REQUIRE(after.width <= (int64_t)DELTA_COUNT(field));
            for (int64_t j = 0; j < after.width; ++j) field[j] += a[j] != b[j];
        }
        DeltaTable info;
        size_t at;
        SPARSE_REQUIRE(direct_packet_table(table, &info, &at));
        if (changed || after.len != before.len || info.ranges || info.shared_tail) {
            fprintf(stderr, "LIVE_DIRECT_INVENTORY %d %s %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64 "\n",
                    table, inventory_table_names[table], after.width, before.len, after.len,
                    changed, first, info.count, info.ranges, info.shared_tail);
            if (changed && after.width > 1) {
                fprintf(stderr, "LIVE_DIRECT_INVENTORY_FIELDS %d", table);
                for (int64_t j = 0; j < after.width; ++j)
                    if (field[j]) fprintf(stderr, " %" PRId64 ":%zu", j, field[j]);
                fputc('\n', stderr);
            }
        }
        if (before.len) free((void *)before.data);
    }
#define REPORT(tag, name, field) \
    do { \
        if (memcmp(&previous_##name->tag##_##field, &current_##name->tag##_##field, \
                   sizeof current_##name->tag##_##field)) \
            fprintf(stderr, "LIVE_DIRECT_INVENTORY_SCALAR %s.%s\n", #name, #field); \
    } while (0)
REPORT_SCALARS
#undef REPORT
}
