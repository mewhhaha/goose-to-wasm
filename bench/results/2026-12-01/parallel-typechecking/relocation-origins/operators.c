static void operation_operand_key(OwnerKey *key, const OwnerView *view, const int64_t *base,
                                  int64_t type) {
    const unsigned count = key->count;
    type_identity(key, view, base, type, 0, true);
    if (key->valid || !direct_build_mode || !getenv("GOOSE_NATIVE_PREFIX_OPERATOR_TYPES") ||
        type < 0 || type >= base[O_TYPES] || type >= view->types.len) return;
    key->valid = true;
    key->count = count;
    key_add(key, INT64_MIN + 2);
    key_add(key, type);
    const uint8_t *descriptor = owner_row(view->types, type, 173);
    for (size_t offset = 0; offset < 173 && key->valid; offset += 8) {
        int64_t word = 0;
        const size_t remaining = 173 - offset;
        memcpy(&word, descriptor + offset, remaining < 8 ? remaining : 8);
        key_add(key, word);
    }
}
