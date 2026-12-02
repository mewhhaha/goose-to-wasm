/* Omit only complete huge-page windows of the node table. A worker
 * maps any needed small-page subranges from its sealed private image. */
#define NODE_WINDOW (2u * 1024u * 1024u)

static bool snapshot_node_windows(const char *path) {
    if (!path) return false;
    const SnapshotTable *nodes = &snapshot_tables[T_P_nodes];
    if (!nodes->pages || NODE_WINDOW % snapshot_page) return false;
    for (size_t i = 0; i < snapshot_range_count; ++i)
        if (snapshot_ranges[i].table == T_P_nodes) return false;
    FILE *file = fopen(path, "re");
    if (!file) return false;
    size_t page, pages, alignment;
    int64_t rows, width;
    bool valid = fscanf(file, "%zu %zu %" SCNd64 " %" SCNd64 " %zu", &page, &pages, &rows, &width, &alignment) == 5 &&
        page == snapshot_page && pages == nodes->pages && rows == nodes->rows && width == nodes->width &&
        alignment == nodes->base % NODE_WINDOW;
    const size_t old_count = snapshot_range_count;
    const size_t old_copies = projection_count;
    size_t first, end, last_omit = 0, last_copy = 0, total = 0;
    unsigned copy;
    int status = EOF;
    while (valid && (status = fscanf(file, "%u %zu %zu", &copy, &first, &end)) == 3) {
        if (first >= end || end > pages || copy > 1) { valid = false; break; }
        if (copy) {
            if (first < last_copy || projection_count == sizeof projection_ranges / sizeof *projection_ranges) {
                valid = false;
                break;
            }
            projection_ranges[projection_count++] = (SnapshotRange){T_P_nodes, first, end};
            last_copy = end;
        } else {
            if ((alignment + first * page) % NODE_WINDOW || (end - first) * page % NODE_WINDOW ||
                first < last_omit || snapshot_range_count == sizeof snapshot_ranges / sizeof *snapshot_ranges) {
                valid = false;
                break;
            }
            snapshot_ranges[snapshot_range_count++] = (SnapshotRange){T_P_nodes, first, end};
            last_omit = end;
            total += end - first;
        }
    }
    valid = valid && status == EOF && !ferror(file) && snapshot_range_count > old_count;
    fclose(file);
    size_t omit = old_count;
    for (size_t i = old_copies; valid && i < projection_count; ++i) {
        const SnapshotRange *range = &projection_ranges[i];
        while (omit < snapshot_range_count && snapshot_ranges[omit].end <= range->first) ++omit;
        valid = omit < snapshot_range_count && snapshot_ranges[omit].first <= range->first &&
                snapshot_ranges[omit].end >= range->end;
    }
    if (valid && projection_count > old_copies) valid = projection_prepare();
    if (!valid) {
        snapshot_range_count = old_count;
        projection_count = old_copies;
        return false;
    }
    fprintf(stderr, "LOWER_NODE_WINDOWS %d %zu %zu %zu\n", staggered_lower,
            snapshot_range_count - old_count, total, projection_count - old_copies);
    return true;
}
