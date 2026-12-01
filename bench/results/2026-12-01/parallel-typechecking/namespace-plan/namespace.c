/* A parsed namespace is a token. Resolve a positive scope outside the
   corresponding lexical arena only when its canonical token has the
   namespace declaration or qualified spelling used by the parser. */
static OwnerRows build_namespace_tokens;
static size_t namespace_samples, namespace_rebased[2];
static bool rebase_parse_namespace;

static bool scope_namespace_token(int64_t id) {
    if (id < 0 || id >= build_namespace_tokens.len || build_namespace_tokens.width != 32)
        return false;
    const uint8_t *token = owner_row(build_namespace_tokens, id, 32);
    if (token[30] != 1 /* T_IDENT */) return false;
    uint16_t source;
    memcpy(&source, token + 28, sizeof source);
    for (int step = -1; step <= 1; step += 2) {
        const uint8_t expected = step < 0 ? 57 /* T_NAMESPACE */ : 15 /* T_COLONCOLON */;
        for (int64_t index = id + step; index >= 0 && index < build_namespace_tokens.len;
             index += step) {
            const uint8_t *neighbor = owner_row(build_namespace_tokens, index, 32);
            if (memcmp(&source, neighbor + 28, sizeof source)) break;
            if (neighbor[30] == 255 /* T_INVALID */) continue;
            if (neighbor[30] == expected) return true;
            break;
        }
    }
    return false;
}

static int node_scope_domain(const LiveNode *node, uint8_t tags, bool before) {
    int domain = build_reference_domain(LF_SCOPE, tags);
    const int64_t limit = before ? planned_ids[O_SCOPES].cut : planned_ids[O_SCOPES].end;
    if (domain != O_SCOPES || node->scope < limit) return domain;
    const int64_t token = known_build_id(O_TOKENS, node->scope);
    const bool spelled = scope_namespace_token(token);
    if (namespace_samples++ < 10)
        fprintf(stderr, "LIVE_BUILD_SCOPE_SAMPLE %d %d %d %d %" PRId64 " %" PRId64 " %d\n",
                before, node->kind, node->type, node->scope, limit, token, spelled);
    if (!rebase_parse_namespace || !spelled) return domain;
    namespace_rebased[before]++;
    return O_TOKENS;
}
