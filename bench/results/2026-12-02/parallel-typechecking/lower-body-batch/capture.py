#!/usr/bin/env python3
"""Use the existing checked-row recorder at three disjoint lower calls."""
import argparse
import ast
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("recorder", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


for stmt in ast.parse(args.recorder.read_text()).body:
    if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
        continue
    call = stmt.value
    if not isinstance(call.func, ast.Name) or call.func.id != "replace":
        continue
    old, new = map(ast.literal_eval, call.args)
    if old.startswith("static void sparse_fault") or old.strip().startswith("if (freeze_appends"):
        insert(old, new)
    elif old == "static int reverse_role(void) {":
        new = new.replace("const OwnedEvent *event) {", "const OwnedEvent *event, const int64_t *base) {")
        new = new.replace("owned->base, sizeof owned->base", "base, O_COUNT * sizeof *base")
        new = new.replace('role == 0 ? "prepare" : "complete"', 'role == 0 ? "ordered" : "worker"')
        insert(old, new)

anchor = "static LowerCheck lower_begin(int64_t base, GRef p, GRef c, int64_t function) {"
insert(anchor, r"""static int64_t lower_capture_fn = -1;
static int64_t lower_capture_base[O_COUNT];
static struct sigaction lower_previous_fault;
static char lower_capture_path[4096];

static void lower_capture_begin(GRef p, GRef c, int64_t function) {
    if (function != ALL_BINDINGS && function != ALL_BODIES && function != FINISH && function != CHECK) return;
    const char *path = getenv("GOOSE_LOWER_CAPTURE");
    if (!path) return;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    if (function >= nodes.len || (cell64(owner_row(nodes, function, 64), 8) & 256)) return;
    SPARSE_REQUIRE(lower_capture_fn < 0);
    int n = snprintf(lower_capture_path, sizeof lower_capture_path, "%s.%" PRId64, path, function);
    SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof lower_capture_path);
    reverse_write_path = lower_capture_path;
    lower_capture_fn = function;
    native_page = (size_t)sysconf(_SC_PAGESIZE);
    owner_lengths(p, c, lower_capture_base);
    const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
    SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &lower_previous_fault) == 0);
    reverse_write_track(p, c, lower_capture_base);
}

static void lower_capture_end(GRef p, GRef c, int64_t function) {
    if (lower_capture_fn != function) return;
    OwnedEvent event = {0};
    owner_lengths(p, c, event.end);
    reverse_write_state(p, c, lower_child, &event, lower_capture_base);
    SPARSE_REQUIRE(sigaction(SIGSEGV, &lower_previous_fault, NULL) == 0);
    reverse_write_path = NULL;
    lower_capture_fn = -1;
}

""" + anchor)
anchor = "    return (LowerCheck){\n"
insert(anchor, "    lower_capture_begin(p, c, function);\n" + anchor)
anchor = "    uint64_t end = delta_ns();\n    const OwnerRows frames"
insert(anchor, "    lower_capture_end(p, c, sample->function);\n" + anchor)
args.output.write_text(source)
