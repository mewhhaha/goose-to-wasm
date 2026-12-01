/* Replace the prior selected ranges with guarded, shape-checked page sets. */
static bool checkout_project_pages(Checkout *task) {
    const char *path = getenv("GOOSE_COMPILE_PRIVATE_PROJECT");
    if (!path) return true;
    FILE *plan = fopen(path, "r");
    if (!plan) return false;
    bool valid = true;
    size_t index = 0, first, end, previous = 0;
    CheckoutExtent *extent = NULL;
    size_t old_guard = 0;
    uint8_t *old_keep = NULL;
    int fields;
    char tag;
    while ((fields = fscanf(plan, " %c %zu %zu", &tag, &first, &end)) == 3) {
        if (tag == 'E') {
            while (index < task->extent_count && !task->extents[index].bytes) ++index;
            if (index >= task->extent_count) { valid = false; break; }
            extent = &task->extents[index++];
            if (extent->slot != first || extent->bytes / native_page != end) {
                valid = false;
                break;
            }
            free(old_keep);
            old_keep = extent->keep;
            old_guard = extent->guarded_pages;
            extent->keep = calloc(end, 1);
            SPARSE_REQUIRE(extent->keep);
            extent->guarded_pages = end;
            if (!old_keep) extent->table = (int)(DELTA_TABLES + extent->slot);
            previous = 0;
        } else if (tag == 'R' && extent && previous <= first &&
                   first < end && end <= extent->guarded_pages) {
            for (size_t page = first; page < end && page < old_guard; ++page)
                if (!old_keep[page]) { valid = false; break; }
            if (!valid) break;
            memset(extent->keep + first, 1, end - first);
            previous = end;
        } else {
            valid = false;
            break;
        }
    }
    free(old_keep);
    while (index < task->extent_count && !task->extents[index].bytes) ++index;
    valid &= fields == EOF && !ferror(plan) && index == task->extent_count;
    fclose(plan);
    return valid;
}
