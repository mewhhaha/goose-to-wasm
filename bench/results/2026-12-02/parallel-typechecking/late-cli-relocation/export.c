/* Capture files are diagnostic only. Both workers keep their normal state. */
static FILE *cli_export_events;
static GRef cli_export_program;
static int64_t cli_export_shared[first_O_COUNT];

static FILE *cli_export_file(const char *path, const char *part) {
    char name[4096];
    int written = snprintf(name, sizeof name, "%s.%c.%s", path, first_cli_speculating ? 'W' : 'P', part);
    SPARSE_REQUIRE(written > 0 && (size_t)written < sizeof name);
    FILE *result = fopen(name, "wb");
    SPARSE_REQUIRE(result);
    return result;
}

static void cli_export_snapshot(const char *path, const char *part, GRef p, GRef c) {
    FILE *out = cli_export_file(path, part);
    SPARSE_REQUIRE(fwrite("GOOSECLI", 1, 8, out) == 8);
    const int64_t tables = first_DELTA_TABLES;
    SPARSE_REQUIRE(fwrite(&tables, sizeof tables, 1, out) == 1);
    for (int t = 0; t < tables; ++t) {
        const first_OwnerRows table = first_owner_table(p, c, t);
        const int64_t shape[] = {table.width, table.len};
        SPARSE_REQUIRE(fwrite(shape, sizeof shape, 1, out) == 1);
        if (table.len) SPARSE_REQUIRE(fwrite(table.data, table.width, table.len, out) == (size_t)table.len);
    }
    SPARSE_REQUIRE(fclose(out) == 0);
}

static void cli_export_lengths(FILE *out, const int64_t *lengths) {
    for (int i = 0; i < first_O_COUNT; ++i) fprintf(out, " %" PRId64, lengths[i]);
    fputc('\n', out);
}

static void cli_export_launch(GRef p, GRef c) {
    if (combined_first_getenv("GOOSE_CLI_EXPORT")) first_owner_lengths(p, c, cli_export_shared);
}

static void cli_export_begin(GRef p, GRef c) {
    const char *path = combined_first_getenv("GOOSE_CLI_EXPORT");
    if (!path) return;
    SPARSE_REQUIRE(!cli_export_events);
    cli_export_snapshot(path, "before", p, c);
    cli_export_program = p;
    cli_export_events = cli_export_file(path, "events");
    fputs("shared", cli_export_events);
    cli_export_lengths(cli_export_events, cli_export_shared);
    fputs("tables", cli_export_events);
    for (int i = 0; i < first_O_COUNT; ++i) fprintf(cli_export_events, " %d", first_own_table[i]);
    fputc('\n', cli_export_events);
}

static void cli_export_event(GRef c, int64_t tag, int64_t fn) {
    int64_t lengths[first_O_COUNT];
    first_owner_lengths(cli_export_program, c, lengths);
    fprintf(cli_export_events, "event %" PRId64 " %" PRId64, tag, fn);
    cli_export_lengths(cli_export_events, lengths);
}

static void cli_export_end(GRef p, GRef c) {
    if (!cli_export_events) return;
    SPARSE_REQUIRE(fclose(cli_export_events) == 0);
    cli_export_events = NULL;
    cli_export_snapshot(combined_first_getenv("GOOSE_CLI_EXPORT"), "after", p, c);
}

/* These are the maps of the accepted prepare packet, before its join
 * releases them. This capture happens before ordered CLI checking. */
static void cli_export_imports(const OwnedMap *maps) {
    const char *path = combined_first_getenv("GOOSE_CLI_EXPORT");
    if (!path) return;
    FILE *out = cli_export_file(path, "imports");
    SPARSE_REQUIRE(fwrite("GOOSEMAP", 1, 8, out) == 8);
    for (int i = 0; i < O_COUNT; ++i) {
        const OwnedMap *map = &maps[i];
        const int64_t count = map->alias ? map->wlen - map->first : 0;
        const int64_t shape[] = {map->first, count, map->plen};
        SPARSE_REQUIRE(count >= 0 && fwrite(shape, sizeof shape, 1, out) == 1);
        if (count) SPARSE_REQUIRE(fwrite(map->alias, sizeof *map->alias, count, out) == (size_t)count);
    }
    SPARSE_REQUIRE(fclose(out) == 0);
}
