#!/usr/bin/env python3
"""Pack only the changed fields of inherited node rows."""
import argparse
from pathlib import Path
import re


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("layout", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


plan = args.layout.read_text().split("cli_patch_plan[] = {", 1)[1].split("};", 1)[0]
masks = [int(value) for value in re.findall(r"\{\d+, \d+, (\d+)\}", plan)]
assert masks
size = sum(4 * (mask.bit_count() + (mask & 3).bit_count()) for mask in masks)
replace(
    """typedef struct {
    first_LiveNode before, after;
    uint16_t unknown_before;
} CliNodeEdit;""",
    f"enum {{ CLI_PATCH_BYTES = {size} }};",
)
replace(
    "    CliNodeEdit edits[CLI_COUNT(cli_patch_plan)];",
    """    uint8_t before[CLI_PATCH_BYTES], after[CLI_PATCH_BYTES];
    uint16_t unknown_before[CLI_COUNT(cli_patch_plan)];""",
)
replace(
    "static bool cli_same_entry(GRef p, GRef c, bool worker) {",
    r'''static uint8_t *cli_write_fields(uint8_t *to, const first_LiveNode *row, unsigned fields) {
    for (; fields; fields &= fields - 1) {
        unsigned bit = __builtin_ctz(fields);
        const size_t width = first_live_fields[bit].width;
        memcpy(to, (const uint8_t *)row + first_live_fields[bit].offset, width);
        to += width;
    }
    return to;
}

static bool cli_same_entry(GRef p, GRef c, bool worker) {''',
)
replace(
    """        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *row = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *row);
            CliNodeEdit *edit = &cli_node_transfer->edits[i];
            edit->unknown_before = cli_translate_node(&edit->before, row, nodes, types, plan->fields, true);
        }""",
    """        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        uint8_t *write_at = cli_node_transfer->before;
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *row = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *row);
            first_LiveNode moved;
            cli_node_transfer->unknown_before[i] = cli_translate_node(&moved, row, nodes, types, plan->fields, true);
            write_at = cli_write_fields(write_at, &moved, plan->fields);
        }
        SPARSE_REQUIRE(write_at == cli_node_transfer->before + CLI_PATCH_BYTES);""",
)
replace(
    """    for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
        const CliPatchPlan *plan = &cli_patch_plan[i];
        const CliNodeEdit *edit = &cli_node_transfer->edits[i];""",
    """    const uint8_t *before = cli_node_transfer->before, *after = cli_node_transfer->after;
    for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
        const CliPatchPlan *plan = &cli_patch_plan[i];""",
)
replace(
    """            const uint8_t *before = (const uint8_t *)&edit->before + offset;
            const uint8_t *after = (const uint8_t *)&edit->after + offset;
            if (!memcmp(live, after, width)) continue;
            if ((edit->unknown_before & (1U << bit)) || memcmp(live, before, width)) {
                cli_transfer_reject(CLI_ENTRY, plan->ordered, 1U << bit);
                free(staged);
                return;
            }
            memcpy((uint8_t *)&staged[i] + offset, after, width);""",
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
)
replace(
    "    cli_staged_nodes = staged;",
    """    SPARSE_REQUIRE(before == cli_node_transfer->before + CLI_PATCH_BYTES &&
                   after == cli_node_transfer->after + CLI_PATCH_BYTES);
    cli_staged_nodes = staged;""",
)
replace(
    """        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *from = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *from);
            uint16_t mask = cli_translate_node(&cli_node_transfer->edits[i].after, from, nodes,
                                               types, plan->fields, false);
            if (mask) {
                cli_transfer_reject(CLI_TRANSLATION, plan->worker, mask);
                return;
            }
        }""",
    """        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        uint8_t *write_at = cli_node_transfer->after;
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *from = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *from);
            first_LiveNode moved;
            uint16_t mask = cli_translate_node(&moved, from, nodes, types, plan->fields, false);
            if (mask) {
                cli_transfer_reject(CLI_TRANSLATION, plan->worker, mask);
                return;
            }
            write_at = cli_write_fields(write_at, &moved, plan->fields);
        }
        SPARSE_REQUIRE(write_at == cli_node_transfer->after + CLI_PATCH_BYTES);""",
)
replace(
    r'''    if (__atomic_load_n(&cli_node_transfer->status, __ATOMIC_ACQUIRE) != 2) {
        fputs("LIVE_CLI_TRANSFER_LATE\n", stderr);''',
    r'''    if (cli_transfer_audit && combined_first_getenv("GOOSE_CLI_TRANSFER_WAIT")) {
        const uint64_t deadline = start + 10000000;
        while (__atomic_load_n(&cli_node_transfer->status, __ATOMIC_ACQUIRE) != 2 &&
               first_delta_ns() < deadline) sched_yield();
    }
    if (__atomic_load_n(&cli_node_transfer->status, __ATOMIC_ACQUIRE) != 2) {
        fputs("LIVE_CLI_TRANSFER_LATE\n", stderr);''',
)
args.output.write_text(source)
