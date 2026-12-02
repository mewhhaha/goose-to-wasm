#!/usr/bin/env python3
"""Capture member body mutations in both live checker images."""
import argparse
import ast
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("recorder", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


for statement in ast.parse(args.recorder.read_text()).body:
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        continue
    call = statement.value
    if not isinstance(call.func, ast.Name) or call.func.id != "replace":
        continue
    old, new = map(ast.literal_eval, call.args)
    if old.startswith("static void sparse_fault") or old.strip().startswith("if (freeze_appends"):
        substitute(old, new)
    elif old == "static int reverse_role(void) {":
        new = new.replace('const OwnedEvent *event) {', 'const OwnedEvent *event, const int64_t *base) {')
        new = new.replace('owned->base, sizeof owned->base', 'base, O_COUNT * sizeof *base')
        new = new.replace('role == 0 ? "prepare" : "complete"', 'role == 0 ? "ordered" : "worker"')
        substitute(old, new)

declaration = "static void member_gate_finish(MemberGateFrame *);"
substitute(declaration, declaration + "\n" + r"""typedef struct {
    GRef p, c;
    bool recording;
} MemberCaptureFrame;
static MemberCaptureFrame member_capture_begin(GRef p, GRef c, int64_t fn);
static void member_capture_finish(MemberCaptureFrame *frame);""")
anchor = "if (member_gate_begin(&gate_frame, g_base, g_s9538, g_s9539, g_s9540)) return;"
substitute(anchor, anchor + "\n" + r"""MemberCaptureFrame capture_frame __attribute__((cleanup(member_capture_finish))) =
    member_capture_begin(g_s9538, g_s9539, g_s9540);""")
anchor = "static void member_broker_close(void) {"
substitute(anchor, r"""static bool member_captured;
static struct sigaction member_capture_previous;
static int64_t member_capture_base[O_COUNT];

static MemberCaptureFrame member_capture_begin(GRef p, GRef c, int64_t fn) {
    if (fn != 294074 || member_captured || !member_broker ||
        first_member_child == (getpid() == member_broker->coordinator))
        return (MemberCaptureFrame){0};
    const uint8_t *node = owner_row(owner_table(p, c, T_P_nodes), fn, 64);
    if (cell32(node, 20) != 513093 || cell64(node, 8) & 256)
        return (MemberCaptureFrame){0};
    reverse_write_path = combined_first_getenv("GOOSE_MEMBER_CAPTURE");
    if (!reverse_write_path) return (MemberCaptureFrame){0};
    member_captured = true;
    native_page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(native_page > 0);
    owner_lengths(p, c, member_capture_base);
    const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
    SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &member_capture_previous) == 0);
    reverse_write_track(p, c, member_capture_base);
    return (MemberCaptureFrame){p, c, true};
}

static void member_capture_finish(MemberCaptureFrame *frame) {
    if (!frame->recording) return;
    OwnedEvent event = {0};
    owner_lengths(frame->p, frame->c, event.end);
    reverse_write_state(frame->p, frame->c, first_member_child, &event, member_capture_base);
    SPARSE_REQUIRE(sigaction(SIGSEGV, &member_capture_previous, NULL) == 0);
    reverse_write_path = NULL;
}

""" + anchor)
args.output.write_text(source)
