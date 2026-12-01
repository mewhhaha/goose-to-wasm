/* Translate only fields that name rows in a changed domain. This runs on
   the freshly copied rows in bounded blocks, preserving allocation order. */
static GS_INLINE void relocate_append_field(int domain, int32_t *field) {
    const OwnedMap *map = &native_maps[domain];
    uint64_t index = (uint64_t)(int64_t)*field - (uint64_t)map->first;
    if (index < (uint64_t)(map->wlen - map->first))
        *field = (int32_t)map->alias[index];
}

static GS_INLINE void relocate_append_row(LiveNode *row, uint8_t tags) {
    if (tags & TAG_QUALIFIER)
        row->integer = ordered_live_node_id(O_TOKENS, row->integer);
    relocate_append_field(O_TOKENS, &row->token);
    relocate_append_field(O_NODES, &row->first);
    relocate_append_field(O_NODES, &row->last);
    relocate_append_field(O_NODES, &row->next);
    relocate_append_field(O_NODES, &row->left);
    relocate_append_field(O_NODES, &row->right);
    relocate_append_field(O_NODES, &row->third);
    relocate_append_field(O_TYPES, &row->type);
    relocate_append_field(O_NODES, &row->symbol);
    if (!(tags & TAG_NODE_SYMBOL))
        relocate_append_field(O_SYMBOLS, &row->symbol);
    relocate_append_field(tags & TAG_MEMBER_NAMESPACE ? O_TOKENS : O_SCOPES, &row->scope);
    if (tags & TAG_TYPE_AUX)
        relocate_append_field(O_TYPES, &row->aux);
    relocate_append_field(O_NODES, &row->aux);
}

static void install_append_blocks(LiveNode *out, LiveAppends work, const OwnedMap *map,
                                  const uint8_t *tags, int64_t ordered_end) {
    if (reverse_relocation.external) {
        for (int64_t i = map->first; i < map->wlen; ++i) {
            int64_t target = map->alias[i - map->first];
            if (target < ordered_end) continue;
            LiveNode row;
            memcpy(&row, live_append(work, i), sizeof row);
            out[target] = live_move_node(row, tags[i - map->first]);
        }
        return;
    }
    const int64_t tile = 128;
    for (int64_t i = map->first; i < map->wlen;) {
        int64_t target = map->alias[i - map->first];
        if (target < ordered_end) {
            ++i;
            continue;
        }
        int64_t count = 1;
        while (count < tile && i + count < map->wlen &&
               map->alias[i + count - map->first] == target + count)
            ++count;
        memcpy(out + target, live_append(work, i), (size_t)count * sizeof *out);
        for (int64_t position = 0; position < count; ++position)
            relocate_append_row(out + target + position, tags[i + position - map->first]);
        i += count;
    }
}
