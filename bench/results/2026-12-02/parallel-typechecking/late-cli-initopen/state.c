/* The table census intentionally perturbs scheduling and is never timed. */
static const char *cli_table_names[first_DELTA_TABLES] = {
/* Table names. */
};

typedef struct {
    int64_t length, width;
    uint8_t *bytes;
} CliCensusTable;

struct CliCensus {
    CliCensusTable table[first_DELTA_TABLES];
};

static struct CliCensus *cli_census_begin(GRef p, GRef c) {
    if (!combined_first_getenv("GOOSE_CLI_CENSUS")) return NULL;
    struct CliCensus *snapshot = calloc(1, sizeof *snapshot);
    if (!snapshot) abort();
    for (size_t i = 0; i < first_DELTA_TABLES; ++i) {
        const first_OwnerRows rows = first_owner_table(p, c, i);
        CliCensusTable *table = &snapshot->table[i];
        table->length = rows.len;
        table->width = rows.width;
        if (!rows.len || rows.width <= 0 || first_sparse_policy[i] != first_SPARSE_ROWS) continue;
        const size_t size = (size_t)rows.len * rows.width;
        table->bytes = malloc(size);
        if (!table->bytes) abort();
        memcpy(table->bytes, rows.data, size);
    }
    return snapshot;
}

static void cli_census_end(struct CliCensus *snapshot, GRef p, GRef c, char role) {
    if (!snapshot) return;
    for (size_t i = 0; i < first_DELTA_TABLES; ++i) {
        CliCensusTable *table = &snapshot->table[i];
        const first_OwnerRows rows = first_owner_table(p, c, i);
        const int64_t shared = rows.len < table->length ? rows.len : table->length;
        int64_t changed = -1;
        if (table->bytes && table->width == rows.width) {
            changed = 0;
            for (int64_t j = 0; j < shared; ++j) {
                size_t offset = (size_t)j * table->width;
                if (memcmp(table->bytes + offset, (const uint8_t *)rows.data + offset, table->width))
                    ++changed;
            }
        }
        free(table->bytes);
        if (table->length == rows.len && changed <= 0) continue;
        fprintf(stderr, "LIVE_CLI_CENSUS %c %zu %s %u %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                role, i, cli_table_names[i] ? cli_table_names[i] : "-",
                (unsigned)first_sparse_policy[i], rows.width, table->length, rows.len, changed);
    }
    free(snapshot);
}
