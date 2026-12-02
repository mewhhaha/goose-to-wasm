#!/usr/bin/env python3
"""Profile canonical map construction and skip irrelevant packet fields."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


def edit_function(name, edits):
    global source
    start = source.index(name)
    end = source.index("\n}\n", start) + len("\n}\n")
    body = source[start:end]
    revised = body
    for old, new in edits:
        assert revised.count(old) == 1, (name, old)
        revised = revised.replace(old, new)
    source = source[:start] + revised + source[end:]


for prefix, settings in (("", "getenv"), ("first_", "combined_first_getenv")):
    def qualified(name):
        return prefix + name

    advance = qualified("scan_rewrite_fields")
    offset = qualified("rewrite_field_offset")
    node_rows = qualified("NodeMutationRows")
    map_type = qualified("OwnedMap")
    marker = f"static void {qualified('live_declaration_aliases')}("
    helpers = f'''// Fast rejection only. Passing rows still use the ordered alias guards.
static bool {qualified("node_field_can_alias")}({node_rows} *rows, const {map_type} *map, bool scope) {{
    unsigned fields;
    uint32_t node;
    const uint8_t *record = {advance}(&rows->cursor, rows->end, &fields, &node);
    unsigned field = scope ? {qualified("LF_SCOPE")} : {qualified("LF_SYMBOL")};
    if (!(fields & (1U << field))) return false;
    if (!scope) {{
        uint16_t mask;
        memcpy(&mask, record - 2, sizeof mask);
        if (mask & {qualified("LF_NODE_SYMBOL")}) return false;
    }}
    const uint8_t *pair = record + {offset}(fields, field);
    if (scope && cell32(pair, 0) != -1) return false;
    int32_t local = cell32(pair, 4);
    return local >= map->first && local < map->wlen && map->alias[local - map->first] < 0;
}}

'''
    replace(marker, helpers + marker)
    for name, mapping, scope in (
        ("live_declaration_aliases", "sym", "false"),
        ("live_scope_aliases", "map", "true"),
    ):
        edit_function(f"static void {qualified(name)}(", [
            ("    const uint8_t *data;\n", f'''    const bool lazy = {settings}("GOOSE_NATIVE_LAZY_ALIAS_SCAN") != NULL;
    const uint8_t *data;
'''),
            (f"    while ((data = {qualified('node_mutation_next')}(&rows))) {{\n",
             f'''    while ((data = {qualified('node_mutation_next')}(&rows))) {{
        if (lazy && !{qualified("node_field_can_alias")}(&rows, {mapping}, {scope})) continue;
'''),
        ])
    edit_function(f"static void {qualified('live_rewrite_aliases')}(", [
        (f'    if ({settings}("GOOSE_NATIVE_SELECTIVE_REWRITE")) {{',
         f'''    if ({settings}("GOOSE_NATIVE_SELECTIVE_REWRITE") ||
        {settings}("GOOSE_NATIVE_LAZY_ALIAS_SCAN")) {{'''),
    ])

    clock = qualified("delta_ns")
    finish = f"static void {qualified('live_finish_node_maps')}(GRef p, GRef c, int64_t *node_len) {{"
    report = qualified("report_map_part")
    replace(finish, fr'''static void {report}(const char *name, uint64_t *stamp) {{
    if (!*stamp) return;
    uint64_t now = {clock}();
    fprintf(stderr, "LIVE_MAP_PART {'early' if prefix else 'later'} %s %" PRIu64 "\n", name, now - *stamp);
    *stamp = {clock}();
}}

{finish}''')
    edits = [(finish + "\n", finish + f'''
    uint64_t stamp = {settings}("GOOSE_NATIVE_MAP_CENSUS") ? {clock}() : 0;
''')]
    for anchor, name in (
        ("refine_node_anchors(p, c);", "anchors"),
        ("live_instance_aliases(p, c);", "instances"),
        ("live_builtin_aliases(p, c, types_used, symbols_used, &builtin_types, &builtin_symbols);", "builtins"),
        ("live_interned_types(p, c, types_used);", "interned_types"),
        ("live_declaration_aliases(p, c, false);", "declarations"),
        ("live_scope_aliases(p, c);", "scopes"),
        ("live_rewrite_aliases(p, c);", "links"),
    ):
        original = qualified(anchor) + "\n"
        edits.append((original, original + f'    {report}("{name}", &stamp);\n'))
    edits.append(('    fprintf(stderr, "LIVE_NODE_ALIASES ', f'    {report}("finish", &stamp);\n'
                  '    fprintf(stderr, "LIVE_NODE_ALIASES '))
    edit_function(finish, edits)

args.output.write_text(source)
