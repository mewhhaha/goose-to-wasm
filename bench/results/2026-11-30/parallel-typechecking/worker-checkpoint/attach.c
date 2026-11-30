static void checkpoint_attach(int table, const OwnedMap *map, size_t width,
                              uint8_t *dest, const uint8_t *ordinary) {
    const SparseDiff *packet = &native_shared->tables[table];
    if (!packet->shared_bytes) return;
    const size_t mask = native_page - 1;
    size_t cohort = 0, compatible = 0, installed = 0, runs = 0;
    uintptr_t base = (uintptr_t)ordinary;
    bool apply = install_mode == 2 && dest == ordinary &&
                 !strcmp(getenv("GOOSE_NATIVE_CHECKPOINT_ATTACH"), "on");
    for (int64_t i = map->first; i < map->wlen;) {
        int64_t slot = map->alias[i - map->first];
        if (slot < map->plen) {
            i++;
            continue;
        }
        int64_t end = i + 1;
        while (end < map->wlen && map->alias[end - map->first] == slot + end - i)
            end++;
        size_t bytes = (size_t)(end - i) * width;
        size_t file = packet->shared_offset + (size_t)(i - map->first) * width;
        uintptr_t at = base + (size_t)slot * width;
        size_t skip = -at & mask;
        SPARSE_REQUIRE(file >= packet->shared_offset &&
                       file + bytes <= packet->shared_offset + packet->shared_bytes);
        if (skip < bytes) {
            size_t aligned = (bytes - skip) & ~mask;
            cohort += aligned;
            if (aligned && !((at ^ file) & mask)) {
                compatible += aligned;
                runs++;
                if (apply) {
                    void *address = (void *)(at + skip);
                    void *set = mmap(address, aligned, PROT_READ | PROT_WRITE,
                                     MAP_SHARED | MAP_FIXED, append_fd, (off_t)(file + skip));
                    SPARSE_REQUIRE(set == address);
                    installed += aligned;
                }
            }
        }
        i = end;
    }
    fprintf(stderr, "LIVE_CHECKPOINT_ATTACH %d %zu %zu %zu %zu\n",
            table, cohort, compatible, installed, runs);
}
