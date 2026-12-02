#!/usr/bin/env python3
"""Time real checker frames under the observed CLI specialization."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "static void first_member_exit(FirstMemberStamp *stamp);",
    """static void first_member_exit(FirstMemberStamp *stamp);
typedef struct {
    uint64_t start;
    GRef program, checker;
    int64_t fn, token, frames, specs;
} CliFrame;
static CliFrame cli_frame_enter(GRef p, GRef c, int64_t fn);
static void cli_frame_exit(CliFrame *frame);""",
)
replace(
    "    first_member_enter(g_s9538, g_s9539, g_s9540);",
    """    first_member_enter(g_s9538, g_s9539, g_s9540);
CliFrame cli_frame __attribute__((cleanup(cli_frame_exit))) =
    cli_frame_enter(g_s9538, g_s9539, g_s9540);""",
)
replace(
    "static bool first_cli_speculating, first_cli_keys;",
    """static bool first_cli_speculating, first_cli_keys;
static _Thread_local FILE *cli_trace_file;

static void cli_trace_open(void) {
    const char *path = combined_first_getenv("GOOSE_CLI_TREE");
    if (!path) return;
    char file[4096];
    int n = snprintf(file, sizeof file, "%s.%c", path, first_cli_speculating ? 'W' : 'P');
    SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof file && !cli_trace_file);
    cli_trace_file = fopen(file, "w");
    SPARSE_REQUIRE(cli_trace_file);
}

static CliFrame cli_frame_enter(GRef p, GRef c, int64_t fn) {
    if (!cli_trace_file || fn < 0) return (CliFrame){0};
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    if (fn >= nodes.len) return (CliFrame){0};
    const uint8_t *row = first_owner_row(nodes, fn, 64);
    return (CliFrame){.start = first_delta_ns(), .program = p, .checker = c,
                      .fn = fn, .token = first_cell32(row, 20),
                      .frames = first_owner_table(p, c, T_C_need_frames).len,
                      .specs = first_owner_table(p, c, T_C_specializations).len};
}

static void cli_frame_exit(CliFrame *frame) {
    if (!frame->start) return;
    const uint64_t end = first_delta_ns();
    GRef p = frame->program, c = frame->checker;
    const int64_t count = first_owner_table(p, c, T_C_need_frames).len - frame->frames;
    if (!count) return;
    fprintf(cli_trace_file, "LIVE_CLI_FRAME %c %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64
            " %" PRId64 " %" PRId64 "\\n",
            first_cli_speculating ? 'W' : 'P', frame->fn, frame->token, frame->start, end,
            count, first_owner_table(p, c, T_C_specializations).len - frame->specs);
}""",
)
replace(
    "    return (FirstCliStamp){\n        .start = first_delta_ns(),",
    """    cli_trace_open();
    return (FirstCliStamp){
        .start = first_delta_ns(),""",
)
replace(
    "static void first_cli_exit(FirstCliStamp *stamp) {\n    if (!stamp->start) return;",
    """static void first_cli_exit(FirstCliStamp *stamp) {
    if (!stamp->start) return;
    if (cli_trace_file) {
        SPARSE_REQUIRE(fclose(cli_trace_file) == 0);
        cli_trace_file = NULL;
    }""",
)
args.output.write_text(source)
