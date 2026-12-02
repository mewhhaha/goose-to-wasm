#!/usr/bin/env python3
"""Record the caller state at entry and exit of the CLI specialization."""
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


replace(
    "static void cli_export_begin(GRef p, GRef c) {",
    r'''static void cli_export_context(GRef c, const char *phase) {
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    fprintf(cli_export_events, "%s %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 "\n", phase,
            (int64_t)checker->C_need_path, (int64_t)checker->C_function_node,
            (int64_t)checker->C_scope, (int64_t)checker->C_flow_clock,
            (int64_t)checker->C_expansion_nodes);
}

static void cli_export_begin(GRef p, GRef c) {''',
)
replace(
    r'''    for (int i = 0; i < first_O_COUNT; ++i) fprintf(cli_export_events, " %d", first_own_table[i]);
    fputc('\n', cli_export_events);''',
    r'''    for (int i = 0; i < first_O_COUNT; ++i) fprintf(cli_export_events, " %d", first_own_table[i]);
    fputc('\n', cli_export_events);
    cli_export_context(c, "entry");''',
)
replace(
    '''    if (!cli_export_events) return;
    SPARSE_REQUIRE(fclose(cli_export_events) == 0);''',
    '''    if (!cli_export_events) return;
    cli_export_context(c, "exit");
    SPARSE_REQUIRE(fclose(cli_export_events) == 0);''',
)
args.output.write_text(source)
