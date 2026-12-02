#!/usr/bin/env python3
"""Generate fixed-shape prefix decoding and contiguous append publication."""
from pathlib import Path
import sys


FIELDS = (
    'integer', 'flags', 'kind', 'token', 'first', 'last', 'next', 'left',
    'right', 'third', 'type', 'symbol', 'scope', 'aux',
)
# Most frequent masks from three actual installs on the frozen workload.
MASKS = (7170, 5122, 2048, 7202, 13447, 7234, 13314, 4098, 7346, 7302, 3072, 7168)


def replace_once(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def fixed_mask(n, mask):
    ops = []
    offset = 0
    for bit, field in enumerate(FIELDS):
        if not (mask & (1 << bit)):
            continue
        width = 8 if bit < 2 else 4
        args = f'{n}map_install_field{width}(out, pos, mask, {bit}, &row->{field}, data + {offset});'
        ops.append('            ' + args)
        offset += 2 * width + (field == 'aux')
    return f'''        case {mask}:
            SPARSE_REQUIRE(end - data >= {offset});
{chr(10).join(ops)}
            data += {offset};
            continue;
'''


def add_fixed_decode(source, n):
    begin = source.index(f'static void {n}live_install_node_prefix(')
    end = source.index('\n}', begin) + 2
    body = source[begin:end]
    body = replace_once(body, '    for (int64_t i = 0; i < count; i++) {',
                        f'''    const char *mode = getenv("GOOSE_BODY_SPAN_APPLY");
    const bool fixed = mode && (*mode == 'p' || *mode == 'b') && !{n}reverse_relocation.external;
    for (int64_t i = 0; i < count; i++) {{''')
    body = replace_once(body, '        while (changed) {',
                        f'''        if (fixed) {{
            {n}LiveNode *row = &out[pos];
            switch (changed) {{
{''.join(fixed_mask(n, mask) for mask in MASKS)}            default: break;
            }}
        }}
        while (changed) {{''')
    helper = f'''
static inline int64_t {n}map_ordered_id(int domain, int64_t id) {{
    const {n}OwnedMap *map = &{n}native_maps[domain];
    return id >= map->first && id < map->wlen ? map->alias[id - map->first] : id;
}}

static inline int32_t {n}map_ordered_symbol(int32_t id, bool node) {{
    id = (int32_t){n}map_ordered_id({n}O_NODES, id);
    return node ? id : (int32_t){n}map_ordered_id({n}O_SYMBOLS, id);
}}

static inline int32_t {n}map_ordered_aux(int32_t id, bool type) {{
    if (type) id = (int32_t){n}map_ordered_id({n}O_TYPES, id);
    return (int32_t){n}map_ordered_id({n}O_NODES, id);
}}

static inline void {n}map_install_field8({n}LiveNode *out, uint32_t pos, uint16_t mask,
                                            unsigned field, int64_t *target, const uint8_t *data) {{
    int64_t old = {n}cell64(data, 0), value = {n}cell64(data, 8), prior = *target;
    if (field == {n}LF_INTEGER && (mask & {n}LF_QUALIFIER))
        value = {n}map_ordered_id({n}O_TOKENS, value);
    if (prior != old && prior != value)
        {n}live_conflict(pos, field, prior, old, value);
    *target = value;
}}

static inline void {n}map_install_field4({n}LiveNode *out, uint32_t pos, uint16_t mask,
                                            unsigned field, int32_t *target, const uint8_t *data) {{
    int32_t prior = *target, old = {n}cell32(data, 0), raw = {n}cell32(data, 4), value = raw;
    if (field == {n}LF_SYMBOL)
        value = {n}map_ordered_symbol(value, mask & {n}LF_NODE_SYMBOL);
    else if (field == {n}LF_AUX)
        value = {n}map_ordered_aux(value, data[8] != 0);
    else if ({n}live_fields[field].domain >= 0)
        value = (int32_t){n}map_ordered_id({n}live_fields[field].domain, value);
    if (prior != old && prior != value) {{
        if (field == {n}LF_SYMBOL) {n}report_binding((const uint8_t *)&out[pos], pos, mask, prior, raw, value);
        if (field >= {n}LF_FIRST && field <= {n}LF_THIRD)
            {n}report_rewrite((const uint8_t *)&out[pos], pos, field, old, prior, raw, value);
        {n}live_conflict(pos, field, prior, old, value);
    }}
    *target = value;
}}
'''
    return source[:begin] + helper + body + source[end:]


def add_append_runs(source, n):
    begin = source.index(f'static void {n}apply_node_plan(')
    end = source.index('\n}', begin) + 2
    body = source[begin:end]
    start = body.index('    for (int64_t i = map->first; i < map->wlen; ++i) {')
    finish = body.index('    fprintf(stderr,', start)
    old = body[start:finish]
    project_begin = source.index(f'static {n}LiveNode {n}live_move_node(')
    project_end = source.index('\n}', project_begin) + 2
    project = source[project_begin:project_end]
    project = project.replace('static ', 'static inline ', 1).replace(f'{n}live_move_node', f'{n}move_ordered_node')
    for before, after in (('live_node_id', 'map_ordered_id'), ('live_symbol', 'map_ordered_symbol'),
                          ('live_aux', 'map_ordered_aux')):
        project = project.replace(n + before, n + after)
    # Canonical target runs may split at aliases or ID reorderings. Use a
    # direct row loop inside the run after the bounds and continuity checks.
    transformed = f'''    const char *mode = getenv("GOOSE_BODY_SPAN_APPLY");
    if (mode && (*mode == 'a' || *mode == 'b') && !{n}reverse_relocation.external) {{
        const int64_t *alias = map->alias;
        int64_t offset = 0, count = map->wlen - map->first;
        while (offset < count) {{
            int64_t target = alias[offset];
            if (target < plan->prior_len) {{
                offset++;
                continue;
            }}
            int64_t length = 1;
            while (offset + length < count && alias[offset + length] == target + length)
                length++;
            SPARSE_REQUIRE(target + length <= {n}live_projected_len);
            const uint8_t *raw = {n}live_append(plan->appends, map->first + offset);
            {n}LiveNode *out = {n}live_projected + target;
            for (int64_t j = 0; j < length; j++) {{
                {n}LiveNode row;
                memcpy(&row, raw + (size_t)j * sizeof row, sizeof row);
                out[j] = {n}move_ordered_node(row, tags[offset + j]);
            }}
            offset += length;
        }}
    }} else {{
{''.join('    ' + line for line in old.splitlines(keepends=True))}    }}
'''
    return source[:begin] + project + '\n\n' + body[:start] + transformed + body[finish:] + source[end:]


source = Path(sys.argv[1]).read_text()
for namespace in ('', 'first_'):
    source = add_fixed_decode(source, namespace)
    source = add_append_runs(source, namespace)
Path(sys.argv[2]).write_text(source)
