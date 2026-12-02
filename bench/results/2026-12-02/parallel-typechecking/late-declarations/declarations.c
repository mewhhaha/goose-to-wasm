/* A return root names a declaration. Keep the worker's copy detached
 * from lexical lookup and match it to the full ordered row at the join. */
static void frontier_detach(uint8_t row[112], const FrontierSymbol *symbol) {
    memcpy(row, symbol->snapshot, 112);
    live_set_word(row, 24, -1); /* scope */
    live_set_word(row, 48, -1); /* next */
    live_set_word(row, 88, -1); /* name_next */
}

static bool frontier_can_declare(const FrontierSymbol *symbol) {
    return frontier_declare_late &&
           (symbol->flags == 0 || symbol->flags == 8) &&
           cell64(symbol->snapshot, 80) < 0 && /* provenance */
           cell64(symbol->snapshot, 96) < 0 && /* component_owner */
           cell64(symbol->snapshot, 104) < 0;  /* component */
}

static const FrontierSymbol *frontier_materialized[FRONTIER_COUNT * FRONTIER_LISTS * FRONTIER_LATE_LIMIT];
static size_t frontier_materialized_count;

static void frontier_declare_symbols(FrontierList *list, GRef p, GRef c) {
    for (size_t i = 0; i < list->late_count; ++i) {
        FrontierSymbol *key = &list->late[i];
        if (key->local >= 0) continue;
        key->local = owner_table(p, c, T_P_symbols).len;
        GRef array = delta_ref(g_address(p), g_address(c), T_P_symbols);
        g_reserve(array, 3, -1, 0, 112, key->local + 1);
        g_set_len(array, 3, -1, 0, key->local + 1);
        OwnerRows symbols = owner_table(p, c, T_P_symbols);
        frontier_detach((uint8_t *)owner_row(symbols, key->local, 112), key);
        SPARSE_REQUIRE(frontier_materialized_count <
                       sizeof frontier_materialized / sizeof *frontier_materialized);
        frontier_materialized[frontier_materialized_count++] = key;
        fprintf(stderr, "LIVE_FRONTIER_DECLARE %" PRId64 " %" PRId64 "\n",
                key->ordered, key->local);
    }
}

static bool frontier_alias_declaration(const FrontierSymbol *key) {
    OwnedMap *map = &native_maps[O_SYMBOLS];
    if (!key->detached || key->local < 0) return true;
    if (key->local < map->first || key->local >= map->wlen ||
        key->ordered < map->first || key->ordered >= map->plen) return false;
    const uint8_t *worker = live_append(live_appends(T_P_symbols), key->local);
    const uint8_t *ordered = owner_row(state.before[T_P_symbols], key->ordered, 112);
    int64_t *alias = &map->alias[key->local - map->first];
    uint8_t detached[112];
    frontier_detach(detached, key);
    if (memcmp(worker, detached, 112) || memcmp(ordered, key->snapshot, 112) ||
        (*alias >= 0 && *alias != key->ordered)) return false;
    *alias = key->ordered;
    fprintf(stderr, "LIVE_FRONTIER_DECLARE_ALIASED %" PRId64 " %" PRId64 "\n",
            key->local, key->ordered);
    return true;
}
