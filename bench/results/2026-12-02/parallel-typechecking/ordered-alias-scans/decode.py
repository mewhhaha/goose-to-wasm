#!/usr/bin/env python3
"""Read just the required fields in one pass over ordered mutations."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


for prefix in ("", "first_"):
    cell = prefix + "cell32"
    directory = source.index(f"static {prefix}NodeDirectory {prefix}coordinator_node_directory;")
    start = source.index("// Fast rejection only.", directory)
    end = source.index(f"static void {prefix}live_declaration_aliases(", start)
    helper = f'''typedef struct {{
    const uint8_t *prior;
    uint32_t node;
    uint16_t mask;
    int32_t kind, token, old, local;
}} {prefix}AliasFields;

// Seek the selected field before touching the ordered row. The same alias
// guards and collision checks still run for every possible match.
static bool {prefix}read_alias_fields({prefix}NodeMutationRows *rows,
                                     const {prefix}OwnedMap *map,
                                     {prefix}OwnerRows nodes, bool scope,
                                     {prefix}AliasFields *out) {{
    unsigned fields;
    const uint8_t *record = {prefix}scan_rewrite_fields(&rows->cursor, rows->end, &fields, &out->node);
    unsigned field = scope ? {prefix}LF_SCOPE : {prefix}LF_SYMBOL;
    if (!(fields & (1U << field))) return false;
    memcpy(&out->mask, record - 2, sizeof out->mask);
    if (!scope && (out->mask & {prefix}LF_NODE_SYMBOL)) return false;
    const uint8_t *pair = record + {prefix}rewrite_field_offset(fields, field);
    out->old = {cell}(pair, 0);
    if (scope && out->old != -1) return false;
    out->local = {cell}(pair, 4);
    if (out->local < map->first || out->local >= map->wlen || map->alias[out->local - map->first] >= 0)
        return false;
    out->prior = {prefix}owner_row(nodes, out->node, 64);
    out->kind = (fields & (1U << {prefix}LF_KIND)) ?
        {cell}(record + {prefix}rewrite_field_offset(fields, {prefix}LF_KIND), 4) : {cell}(out->prior, 16);
    out->token = (fields & (1U << {prefix}LF_TOKEN)) ?
        {cell}(record + {prefix}rewrite_field_offset(fields, {prefix}LF_TOKEN), 4) : {cell}(out->prior, 20);
    return true;
}}

'''
    source = source[:start] + helper + source[end:]

    for name, mapping, field, scope in (
        ("live_declaration_aliases", "sym", 52, False),
        ("live_scope_aliases", "map", 56, True),
    ):
        start = source.index(f"static void {prefix}{name}(")
        end = source.index("\n}\n", start)
        body = source[start:end]
        before = body.index("        if (lazy && !")
        after = body.index(f"        int32_t canonical = {cell}(prior_node, {field});", before)
        original = body[before:after]
        legacy = original.split("\n", 1)[1]
        legacy = (legacy.replace("        uint32_t node;\n        uint16_t mask;\n", "")
                  .replace("        const uint8_t *prior_node = ", "        prior_node = ")
                  .replace("        int32_t kind = ", "        kind = ")
                  .replace(f", token = {cell}(prior_node, 20);", f"; token = {cell}(prior_node, 20);")
                  .replace("        int32_t local = -1;\n", "")
                  .replace("        int32_t original = 0, local = -1;\n", ""))
        declarations = "        int32_t original = 0;\n" if scope else ""
        read_old = "            original = fields.old;\n" if scope else ""
        replacement = f'''        uint32_t node;
        uint16_t mask;
        const uint8_t *prior_node;
        int32_t kind, token, local = -1;
{declarations}        if (lazy) {{
            {prefix}AliasFields fields;
            if (!{prefix}read_alias_fields(&rows, {mapping}, nodes, {"true" if scope else "false"}, &fields))
                continue;
            node = fields.node;
            mask = fields.mask;
            kind = fields.kind;
            token = fields.token;
            local = fields.local;
            prior_node = fields.prior;
{read_old}        }} else {{
'''
        replacement += "".join("    " + line for line in legacy.splitlines(keepends=True))
        replacement += "        }\n"
        assert body.count(original) == 1
        source = source[:start] + body.replace(original, replacement) + source[end:]

args.output.write_text(source)
