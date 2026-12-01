static void install_index_tail(const PlainPlan *plan, const SparseDiff *diff) {
    const size_t width = (size_t)diff->width;
    const size_t record = sizeof(uint32_t) + width;
    SPARSE_REQUIRE(plan->by >= 0 && width == (size_t)plan->out.width &&
                   diff->appended <= native_shared->bytes &&
                   diff->index_rows <= (native_shared->bytes - diff->appended) / record);
    const uint8_t *log = native_shared->data + diff->appended;
    const OwnedMap *map = &native_maps[plan->by];
    const int bias = plan->table == T_C_root_symbols ? 9 : 0;
    int64_t previous = plan->prefix - 1;
    for (size_t i = 0; i < diff->index_rows; ++i, log += record) {
        const int64_t source = (uint32_t)cell32(log, 0);
        SPARSE_REQUIRE(source > previous && source < diff->worker_len);
        previous = source;
        const int64_t slot = indexed_slot(plan->table, plan->by, source);
        if (source >= map->first + bias && slot < map->plen + bias) continue;
        SPARSE_REQUIRE(slot >= 0 && slot < plan->size);
        uint8_t *target = plan->out.data + (size_t)slot * width;
        memcpy(target, log + sizeof(uint32_t), width);
        state_relocate(plan->table, target);
    }
}
