/* The worker and launch baseline share an ID space. Keep the coordinator's
   value when the worker leaves the field and its reference domain unchanged. */
static bool canonical_node_cell(const uint8_t *row, size_t field, int domain, int64_t *value) {
    const int64_t raw = build_field(row, field);
    if (domain < 0 || raw < 0) {
        *value = raw;
        return true;
    }
    const int64_t id = known_build_id(domain, raw);
    if (id < 0 || (live_fields[field].width == 4 && id > INT32_MAX)) return false;
    *value = id;
    return true;
}

static int merge_build_node_fields(LiveNode *out, const LiveNode *worker, const LiveNode *base,
                                   uint8_t worker_tags, const uint8_t *prior, size_t *unmapped) {
    uint8_t *result = (uint8_t *)out;
    const uint8_t *after = (const uint8_t *)worker, *before = (const uint8_t *)base;
    const uint8_t base_tags = live_node_tags(base);
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const size_t at = live_fields[field].offset, width = live_fields[field].width;
        const int from_domain = build_reference_domain(field, base_tags);
        const int into_domain = build_reference_domain(field, worker_tags);
        if (from_domain == into_domain && !memcmp(after + at, before + at, width)) {
            memcpy(result + at, prior + at, width);
            continue;
        }
        int64_t new_value, old_value;
        if (!canonical_node_cell(after, field, into_domain, &new_value) ||
            !canonical_node_cell(before, field, from_domain, &old_value)) {
            unmapped[field]++;
            return -2;
        }
        const int64_t coordinator = build_field(prior, field);
        if (new_value == old_value) new_value = coordinator;
        else if (coordinator != old_value && coordinator != new_value) return (int)field;
        if (width == 8) live_set_word(result, at, new_value);
        else state_put32(result, at, new_value);
    }
    return -1;
}
