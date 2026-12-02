#!/usr/bin/env python3
"""Move relocation off the worker's publication path."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace('#include "late-cli-layout.h"', '#include "late-cli-layout-raw.h"')
replace("    uint16_t unknown_before[CLI_COUNT(cli_patch_plan)];\n", "")
a = source.index("static uint16_t cli_translate_node(")
b = source.index("    uint16_t missing = 0;", a)
source = source[:a] + r'''static uint16_t cli_translate_node(first_LiveNode *out, const first_LiveNode *row,
                                   uint16_t fields, unsigned tags) {
    *out = *row;
    const int symbol = tags & 1 ? CLI_NODES : CLI_SYMBOLS;
    const int aux = tags & 4 ? CLI_TYPES : CLI_NODES;
    const int scope = tags & 8 ? CLI_TOKENS : CLI_SCOPES;
''' + source[b:]
a = source.index("static uint16_t cli_translate_node(")
b = source.index("static uint8_t *cli_write_fields(", a)
part = source[a:b].replace("    if ((kind == first_NK_NAME || kind == first_NK_TYPE_NAME) && row->aux >= 0) {",
                           "    if (tags & 2) {")
source = source[:a] + part + source[b:]
replace(
    "static bool cli_same_entry(GRef p, GRef c, bool worker) {",
    r'''static const uint8_t *cli_read_fields(const uint8_t *from, first_LiveNode *row, unsigned fields) {
    memset(row, 0, sizeof *row);
    for (; fields; fields &= fields - 1) {
        unsigned bit = __builtin_ctz(fields);
        const size_t width = first_live_fields[bit].width;
        memcpy((uint8_t *)row + first_live_fields[bit].offset, from, width);
        from += width;
    }
    return from;
}

static bool cli_same_entry(GRef p, GRef c, bool worker) {''',
)
replace("        first_OwnerRows types = first_owner_table(p, c, T_P_types);\n"
        "        uint8_t *write_at = cli_node_transfer->before;",
        "        uint8_t *write_at = cli_node_transfer->before;")
replace(
    """            first_LiveNode moved;
            cli_node_transfer->unknown_before[i] = cli_translate_node(&moved, row, nodes, types, plan->fields, true);
            write_at = cli_write_fields(write_at, &moved, plan->fields);""",
    "            write_at = cli_write_fields(write_at, row, plan->fields);",
)
replace(
    "    first_LiveNode *staged = malloc(CLI_COUNT(cli_patch_plan) * sizeof *staged);",
    "    first_LiveNode *staged = malloc(CLI_COUNT(cli_patch_plan) * sizeof *staged +\n"
    "                                    sizeof cli_node_transfer->appended);",
)
replace(
    """        staged[i] = *row;
        for (unsigned rem = plan->fields; rem; rem &= rem - 1) {""",
    """        first_LiveNode raw_before, raw_after, moved_before, moved_after;
        before = cli_read_fields(before, &raw_before, plan->fields);
        after = cli_read_fields(after, &raw_after, plan->fields);
        const uint16_t unknown = cli_translate_node(&moved_before, &raw_before, plan->fields, cli_before_tags[i]);
        const uint16_t missing = cli_translate_node(&moved_after, &raw_after, plan->fields, cli_after_tags[i]);
        if (missing) {
            cli_transfer_reject(CLI_TRANSLATION, plan->worker, missing);
            free(staged);
            return;
        }
        staged[i] = *row;
        for (unsigned rem = plan->fields; rem; rem &= rem - 1) {""",
)
replace(
    """            if (memcmp(live, after, width)) {
                if ((cli_node_transfer->unknown_before[i] & (1U << bit)) || memcmp(live, before, width)) {
                    cli_transfer_reject(CLI_ENTRY, plan->ordered, 1U << bit);
                    free(staged);
                    return;
                }
                memcpy((uint8_t *)&staged[i] + offset, after, width);
            }
            before += width;
            after += width;""",
    """            const uint8_t *old = (const uint8_t *)&moved_before + offset;
            const uint8_t *new = (const uint8_t *)&moved_after + offset;
            if (!memcmp(live, new, width)) continue;
            if ((unknown & (1U << bit)) || memcmp(live, old, width)) {
                cli_transfer_reject(CLI_ENTRY, plan->ordered, 1U << bit);
                free(staged);
                return;
            }
            memcpy((uint8_t *)&staged[i] + offset, new, width);""",
)
replace(
    "    cli_staged_nodes = staged;",
    """    first_LiveNode *tail = staged + CLI_COUNT(cli_patch_plan);
    for (size_t i = 0; i < CLI_COUNT(cli_append_tags); ++i) {
        uint16_t missing = cli_translate_node(&tail[i], &cli_node_transfer->appended[i],
                                               CLI_ALL_FIELDS, cli_append_tags[i]);
        if (missing) {
            cli_transfer_reject(CLI_TRANSLATION, i, missing);
            free(staged);
            return;
        }
    }
    cli_staged_nodes = staged;""",
)
replace(
    "        first_OwnerRows types = first_owner_table(p, c, T_P_types);\n"
    "        uint8_t *write_at = cli_node_transfer->after;",
    "        uint8_t *write_at = cli_node_transfer->after;",
)
a = source.index("            first_LiveNode moved;", source.index("static void cli_transfer_after("))
b = source.index("        cli_node_transfer->ready = first_delta_ns();", a)
source = source[:a] + """            write_at = cli_write_fields(write_at, from, plan->fields);
        }
        SPARSE_REQUIRE(write_at == cli_node_transfer->after + CLI_PATCH_BYTES);
        for (size_t k = 0; k < CLI_COUNT(cli_append_plan); ++k) {
            const CliMapRun *run = &cli_append_plan[k];
            const uint8_t *from = first_owner_row(nodes, run->worker, sizeof(first_LiveNode));
            first_LiveNode *to = cli_node_transfer->appended + run->ordered - CLI_ORDERED_FIRST;
            memcpy(to, from, run->count * sizeof *to);
        }
""" + source[b:]
replace("bad_append = memcmp(after, cli_node_transfer->appended, sizeof cli_node_transfer->appended) != 0;",
        "bad_append = memcmp(after, cli_staged_nodes + CLI_COUNT(cli_patch_plan),\n"
        "                                sizeof cli_node_transfer->appended) != 0;")
args.output.write_text(source)
