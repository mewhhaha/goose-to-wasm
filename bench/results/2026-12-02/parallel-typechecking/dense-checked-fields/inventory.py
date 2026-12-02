#!/usr/bin/env python3
"""Inventory the three checked-node packets without changing their writes."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()
for prefix, role in (('', 'later'), ('first_', 'compile')):
    def symbol(name):
        return prefix + name

    anchor = f'static bool {symbol("live_project_nodes")}(GRef p, GRef c) {{'
    assert value.count(anchor) == 1, anchor
    probe = '''
static void PREFIXreport_fields(void) {
    const PREFIXSparseDiff *packet = &PREFIXnative_shared->tables[T_P_nodes];
    const uint8_t *cursor = PREFIXnative_shared->data + packet->mutations;
    const uint8_t *end = PREFIXnative_shared->data + packet->appended;
    size_t fields[PREFIXLF_COUNT] = {0}, only_attributes = 0, inherited_ids = 0;
    size_t original_pages = 0, attribute_pages = 0;
    uint32_t last_original = UINT32_MAX, last_attributes = UINT32_MAX;
    const unsigned attributes = (1U << PREFIXLF_FLAGS) | (1U << PREFIXLF_TYPE) |
                                (1U << PREFIXLF_SYMBOL) | (1U << PREFIXLF_SCOPE);
    for (int64_t row = 0; row < packet->count; ++row) {
        uint32_t node;
        unsigned changed;
        const uint8_t *words = PREFIXscan_rewrite_fields(&cursor, end, &changed, &node);
        uint32_t page = node / (PREFIXnative_page / 64);
        if (page != last_original) { ++original_pages; last_original = page; }
        if (!(changed & ~attributes)) {
            ++only_attributes;
            if (page != last_attributes) { ++attribute_pages; last_attributes = page; }
            uint16_t mask;
            memcpy(&mask, words - sizeof mask, sizeof mask);
            bool stable = true;
            for (unsigned field = PREFIXLF_TYPE; field <= PREFIXLF_SCOPE; ++field) {
                if (!(changed & (1U << field))) continue;
                int32_t id = PREFIXcell32(words + PREFIXrewrite_field_offset(changed, field), 4);
                int domain = field == PREFIXLF_TYPE ? PREFIXO_TYPES : field == PREFIXLF_SCOPE ? PREFIXO_SCOPES :
                    (mask & PREFIXLF_NODE_SYMBOL ? PREFIXO_NODES : PREFIXO_SYMBOLS);
                stable &= id < PREFIXowned->base[domain];
            }
            inherited_ids += stable;
        }
        for (unsigned bit = 0; bit < PREFIXLF_COUNT; ++bit) fields[bit] += (changed >> bit) & 1;
    }
    SPARSE_REQUIRE(cursor == end);
    char line[512];
    int n = snprintf(line, sizeof line, "LIVE_DENSE_FIELD_INVENTORY ROLE %d %" PRId64
            " %zu %zu %zu %zu", PREFIXstream_stage, packet->count, only_attributes,
            inherited_ids, original_pages, attribute_pages);
    SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof line - 1);
    for (unsigned bit = 0; bit < PREFIXLF_COUNT; ++bit) {
        int added = snprintf(line + n, sizeof line - (size_t)n, " %zu", fields[bit]);
        SPARSE_REQUIRE(added > 0 && (size_t)(n + added) < sizeof line - 1);
        n += added;
    }
    line[n++] = '\\n';
    SPARSE_REQUIRE(write(STDERR_FILENO, line, (size_t)n) == n);
}

'''.replace('PREFIX', prefix).replace('ROLE', role)
    code = (f'\n    if ({"combined_first_getenv" if prefix else "getenv"}'
            f'("GOOSE_NATIVE_FIELD_INVENTORY")) {symbol("report_fields")}();')
    value = value.replace(anchor, probe + anchor + code)
target.write_text(value)
