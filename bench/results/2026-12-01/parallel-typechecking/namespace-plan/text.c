/* Pair the text of already matched synthetic tokens before assigning the
   remaining byte offsets. The new text and interning table stay off to the
   side until they can be compared with the ordered check. */
enum { BUILD_TOKEN_WIDTH = 32, BUILD_IDENT = 1 };
static const size_t token_kind_offset = 30;

static void pair_text_range(BuildAllocationMap *map, const BuildRows *raw, OwnerRows prior,
                            int64_t w, int64_t p, int64_t length) {
    if (length <= 0 || w < map->cut || w > map->end || length > map->end - w ||
        p < 0 || p > prior.len || length > prior.len - p) return;
    if (memcmp(build_append_row(raw, w), owner_row(prior, p, 1), (size_t)length)) return;
    for (int64_t j = 0; j < length; ++j) {
        const int64_t slot = w + j - map->cut;
        if (map->blocked[slot] || (map->forward[slot] >= 0 && map->forward[slot] != p + j))
            return;
    }
    for (int64_t j = 0; j < length; ++j) map->forward[w + j - map->cut] = p + j;
}

static void pair_build_text(GRef p, GRef c) {
    BuildAllocationMap *txt = &planned_ids[O_TEXT];
    const BuildAllocationMap *tok = &planned_ids[O_TOKENS];
    OwnerRows texts = owner_table(p, c, T_P_text), tokens = owner_table(p, c, T_P_tokens);
    BuildRows worker_text = {0}, worker_tokens = {0};
    if (!read_build_appends(T_P_text, txt->cut, txt->end, 1, &worker_text) ||
        !read_build_appends(T_P_tokens, tok->cut, tok->end, BUILD_TOKEN_WIDTH, &worker_tokens))
        goto done;
    size_t matches = 0;
    for (int64_t i = tok->cut; i < tok->end; ++i) {
        const int64_t id = tok->forward[i - tok->cut];
        if (id < 0 || id >= tokens.len) continue;
        const uint8_t *w = build_append_row(&worker_tokens, i);
        const uint8_t *b = owner_row(tokens, id, BUILD_TOKEN_WIDTH);
        if (w[token_kind_offset] != b[token_kind_offset]) continue;
        const int64_t wstart = cell32(w, 8), bstart = cell32(b, 8);
        const int64_t n = cell32(w, 12) - wstart;
        if (n == cell32(b, 12) - bstart)
            pair_text_range(txt, &worker_text, texts, wstart, bstart, n);
        if (w[token_kind_offset] != BUILD_IDENT && cell32(w, 20) == cell32(b, 20))
            pair_text_range(txt, &worker_text, texts, cell32(w, 16), cell32(b, 16), cell32(w, 20));
        matches++;
    }
    fprintf(stderr, "LIVE_BUILD_TEXT_ANCHORS %zu\n", matches);
done:
    free(worker_text.data);
    free(worker_tokens.data);
}

typedef struct {
    BuildRows text, tokens;
    int32_t *identifiers;
    size_t capacity;
    int64_t count;
} BuildTextProjection;

static BuildTextProjection build_text;

static const uint8_t *staged_token(OwnerRows prior, const BuildRows *staged, int64_t index) {
    if (index < 0) return NULL;
    return index < prior.len ? owner_row(prior, index, BUILD_TOKEN_WIDTH) :
           build_append_row(staged, index);
}

static const uint8_t *staged_spelling(OwnerRows prior, const BuildRows *staged,
                                      int64_t start, int64_t end) {
    if (start < 0 || start >= end) return NULL;
    if (end <= prior.len) return owner_row(prior, start, 1);
    return end <= staged->end ? build_append_row(staged, start) : NULL;
}

static bool translate_token_text(uint8_t *row) {
    const int64_t start = cell32(row, 8), end = cell32(row, 12);
    const int64_t base = cell32(row, 16);
    const bool ident = row[token_kind_offset] == BUILD_IDENT && base > 0;
    const int64_t canonical_start = known_build_id(O_TEXT, start);
    const int64_t canonical_end = end > 0 ? known_build_id(O_TEXT, end - 1) + 1 : end;
    const int64_t canonical_base = ident ? known_build_id(O_TOKENS, base - 1) + 1 :
                                           known_build_id(O_TEXT, base);
    if ((start >= 0 && canonical_start < 0) || (end > 0 && canonical_end <= 0) ||
        (ident && canonical_base <= 0) || (!ident && base >= 0 && canonical_base < 0))
        return false;
    state_put32(row, 8, canonical_start);
    state_put32(row, 12, canonical_end);
    state_put32(row, 16, canonical_base);
    return true;
}

static bool rebase_generated_spelling(const uint8_t *token, const BuildRows *raw,
                                       BuildRows *translated) {
    const int64_t start = cell32(token, 8), end = cell32(token, 12);
    if (start < raw->first || end > raw->end || end - start <= 8) return true;
    const uint8_t *chars = build_append_row(raw, start);
    if (memcmp(chars, "__goose_", 8)) return true;
    static const char *const prefixes[] = {
        "__goose_operation", "__goose_a", "__goose_b", "__goose_index",
        "__goose_result", "__goose_left_payload", "__goose_right_payload",
        "__goose_render_builder", "__goose_render_argument", "__goose_unused_parameter",
        "__goose_update_target", "__goose_update_old",
    };
    for (size_t i = 0; i < DELTA_COUNT(prefixes); ++i) {
        const size_t prefix = strlen(prefixes[i]);
        if (end - start <= (int64_t)prefix || memcmp(chars, prefixes[i], prefix)) continue;
        const int64_t first_digit = start + (int64_t)prefix;
        int64_t local_node = 0;
        for (int64_t at = end; at-- > first_digit;) {
            const uint8_t ch = raw->data[at - raw->first];
            if (ch < 'a' || ch > 'z' || local_node > INT32_MAX / 26) return true;
            local_node = local_node * 26 + ch - 'a';
        }
        // The relay only renumbers generated names that refer to new nodes.
        const BuildAllocationMap *nodes = &planned_ids[O_NODES];
        if (local_node < nodes->cut || local_node >= nodes->end) return true;
        int64_t node = known_build_id(O_NODES, local_node);
        if (node < 0) return false;
        for (int64_t at = first_digit; at < end; ++at) {
            const int64_t id = known_build_id(O_TEXT, at);
            if (id < translated->first || id >= translated->end) return false;
            translated->data[id - translated->first] = (uint8_t)('a' + node % 26);
            node /= 26;
            if ((node == 0) != (at == end - 1)) return false;
        }
        return true;
    }
    return true;
}

static bool stage_build_interning(BuildTextProjection *project, OwnerRows prior_tokens,
                                  OwnerRows prior_text) {
    for (int64_t i = project->tokens.first; i < project->tokens.end; ++i) {
        uint8_t *token = project->tokens.data + (size_t)(i - project->tokens.first) * BUILD_TOKEN_WIDTH;
        if (token[token_kind_offset] != BUILD_IDENT || cell32(token, 16) <= 0) continue;
        const int64_t start = cell32(token, 8), end = cell32(token, 12);
        const uint8_t *text = staged_spelling(prior_text, &project->text, start, end);
        if (!text) return false;
        uint32_t hash = 2166136261U;
        for (int64_t j = 0; j < end - start; ++j) hash = (hash ^ text[j]) * 16777619U;
        live_set_word(token, 0, hash);
        const size_t mask = project->capacity - 1;
        size_t slot = hash & mask;
        for (size_t probe = 0; probe < project->capacity; ++probe, slot = (slot + 1) & mask) {
            const int32_t old_id = project->identifiers[slot];
            if (!old_id) {
                if (i >= INT32_MAX || (uint64_t)(project->count + 1) * 2 > project->capacity)
                    return false;
                project->identifiers[slot] = (int32_t)(i + 1);
                project->count++;
                break;
            }
            const uint8_t *other = staged_token(prior_tokens, &project->tokens, old_id - 1);
            if (!other || old_id > i) return false;
            if (cell64(other, 0) != hash) continue;
            const int64_t a = cell32(other, 8), b = cell32(other, 12);
            const uint8_t *other_text = staged_spelling(prior_text, &project->text, a, b);
            if (other_text && end - start == b - a && !memcmp(other_text, text, (size_t)(end - start)))
                break;
        }
        if (!project->identifiers[slot]) return false;
        state_put32(token, 16, project->identifiers[slot]);
    }
    return true;
}

static bool stage_text_rows(GRef p, GRef c, BuildRows *raw_text, BuildRows *raw_tokens) {
    const BuildAllocationMap *txt = &planned_ids[O_TEXT], *tok = &planned_ids[O_TOKENS];
    const OwnerRows text_before = owner_table(p, c, T_P_text);
    const OwnerRows tokens_before = owner_table(p, c, T_P_tokens);
    const OwnerRows ids_before = owner_table(p, c, T_P_ident_table);
    if (!read_build_appends(T_P_text, txt->cut, txt->end, 1, raw_text) ||
        !read_build_appends(T_P_tokens, tok->cut, tok->end, BUILD_TOKEN_WIDTH, raw_tokens))
        return false;
    if (!ids_before.len || ids_before.width != 4 ||
        (ids_before.len & (ids_before.len - 1))) return false;
    build_text.text = (BuildRows){malloc((size_t)(txt->final - txt->prior) + 1),
                                 txt->prior, txt->final, 1};
    build_text.tokens = (BuildRows){malloc((size_t)(tok->final - tok->prior) * BUILD_TOKEN_WIDTH + 1),
                                   tok->prior, tok->final, BUILD_TOKEN_WIDTH};
    build_text.capacity = (size_t)ids_before.len;
    build_text.identifiers = malloc(build_text.capacity * sizeof *build_text.identifiers);
    SPARSE_REQUIRE(build_text.text.data && build_text.tokens.data && build_text.identifiers);
    memcpy(build_text.identifiers, ids_before.data, build_text.capacity * sizeof *build_text.identifiers);
    build_text.count = ((const DeltaProgram *)g_address(p))->P_ident_count;
    for (int64_t i = txt->cut; i < txt->end; ++i) {
        const int64_t id = txt->forward[i - txt->cut];
        if (id < txt->prior) continue;
        build_text.text.data[id - txt->prior] = *build_append_row(raw_text, i);
    }
    for (int64_t i = tok->cut; i < tok->end; ++i) {
        const int64_t id = tok->forward[i - tok->cut];
        if (id < tok->prior) continue;
        uint8_t *target = build_text.tokens.data + (size_t)(id - tok->prior) * BUILD_TOKEN_WIDTH;
        const uint8_t *raw = build_append_row(raw_tokens, i);
        if (!rebase_generated_spelling(raw, raw_text, &build_text.text)) return false;
        memcpy(target, raw, BUILD_TOKEN_WIDTH);
        if (!translate_token_text(target)) return false;
    }
    return stage_build_interning(&build_text, tokens_before, text_before);
}

static void stage_text_projection(GRef p, GRef c) {
    BuildRows raw_text = {0}, raw_tokens = {0};
    const bool ok = stage_text_rows(p, c, &raw_text, &raw_tokens);
    free(raw_text.data);
    free(raw_tokens.data);
    if (ok) {
        fprintf(stderr, "LIVE_BUILD_TEXT_STAGE %" PRId64 " %" PRId64 "\n",
                build_text.text.end - build_text.text.first, build_text.tokens.end - build_text.tokens.first);
        return;
    }
    free(build_text.text.data);
    free(build_text.tokens.data);
    free(build_text.identifiers);
    build_text = (BuildTextProjection){0};
    fputs("LIVE_BUILD_TEXT_REJECT\n", stderr);
}

static void audit_text_projection(GRef p, GRef c) {
    if (!build_text.identifiers) return;
    const BuildRows *rows[] = {&build_text.text, &build_text.tokens};
    const int tables[] = {T_P_text, T_P_tokens};
    for (size_t i = 0; i < DELTA_COUNT(rows); ++i) {
        const BuildRows *view = rows[i];
        const OwnerRows actual = owner_table(p, c, tables[i]);
        size_t mismatch = 0;
        for (int64_t id = view->first; id < view->end && id < actual.len; ++id) {
            const uint8_t *a = build_append_row(view, id), *b = owner_row(actual, id, view->width);
            if (!memcmp(a, b, view->width)) continue;
            if (mismatch++ < 10) {
                size_t at = 0;
                while (a[at] == b[at]) at++;
                fprintf(stderr, "LIVE_BUILD_TEXT_ROW %d %" PRId64 " %zu %u %u\n", tables[i], id, at, a[at], b[at]);
            }
        }
        fprintf(stderr, "LIVE_BUILD_TEXT_COMPARE %d %" PRId64 " %" PRId64 " %zu\n",
                tables[i], view->end - view->first, actual.len - view->first, mismatch);
    }
    const OwnerRows ids = owner_table(p, c, T_P_ident_table);
    const bool equal = (uint64_t)ids.len == build_text.capacity &&
                       !memcmp(ids.data, build_text.identifiers, build_text.capacity * sizeof *build_text.identifiers);
    const int64_t count = ((const DeltaProgram *)g_address(p))->P_ident_count;
    fprintf(stderr, "LIVE_BUILD_TEXT_INTERN %d %" PRId64 " %" PRId64 "\n", equal, build_text.count, count);
    free(build_text.text.data);
    free(build_text.tokens.data);
    free(build_text.identifiers);
    build_text = (BuildTextProjection){0};
}
