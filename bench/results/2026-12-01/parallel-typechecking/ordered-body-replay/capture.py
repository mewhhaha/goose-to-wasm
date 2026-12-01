#!/usr/bin/env python3
"""Record the ordered and speculative mutations of the same checker body."""
import ast
from pathlib import Path
import subprocess
import sys


source, output, recorder, granules = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


for node in ast.parse(recorder.read_text()).body:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        continue
    call = node.value
    if isinstance(call.func, ast.Name) and call.func.id == "replace":
        anchor, replacement = map(ast.literal_eval, call.args)
        if anchor.startswith("static void sparse_fault") or anchor.startswith("static int reverse_role"):
            replace(anchor, replacement)
        elif anchor.strip().startswith("if (freeze_appends"):
            replace(anchor, replacement)

replace("role == 0 ? \"prepare\" : \"complete\"", "role == 0 ? \"ordered\" : \"worker\"")
replace("static const char *reverse_write_path;", """static const char *reverse_write_path;
static int64_t ordered_capture_target = -1;
static int32_t ordered_capture_event = -1;""")
replace("static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {\n",
        """static void ordered_capture_frame(int64_t tag, int64_t fn, GRef c, bool before);
static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {
""")
replace("""    native_owner_event(tag, fn, lengths);
    return true;
}""", """    ordered_capture_frame(tag, fn, c, true);
    native_owner_event(tag, fn, lengths);
    ordered_capture_frame(tag, fn, c, false);
    return true;
}""")
replace("static int reverse_role(void) {", r"""static void ordered_capture_frame(int64_t tag, int64_t fn, GRef c, bool before) {
    if (fn != ordered_capture_target || !reverse_write_path || prepare_ordered_tape ||
        !owned || owned_side < 0 ||
        (owned_side == WORKER && (stream_stage != 1 || stream_target != 1028544)))
        return;
    OwnedTape *tape = &owned->side[owned_side];
    if (!tape->depth) return;
    int32_t index = tape->stack[tape->depth - 1];
    OwnedEvent *event = &tape->events[index];
    GRef p = root_trace_program;
    if (tag == 1 && !before && ordered_capture_event == -1) {
        ordered_capture_event = index;
        if (owned_side == PREDECESSOR) {
            const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
            SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &sparse_previous) == 0);
        }
        reverse_write_track(p, c, event->begin);
    } else if (tag == 2 && before && index == ordered_capture_event) {
        // The ordinary event callback writes its end cursors next.
        for (int domain = 0; domain < O_COUNT; domain++)
            memcpy(&event->end[domain], owner_cursors[domain], sizeof event->end[domain]);
        event->end[O_FLOW]++;
        reverse_write_state(p, c, owned_side == WORKER, event);
        if (owned_side == PREDECESSOR)
            SPARSE_REQUIRE(sigaction(SIGSEGV, &sparse_previous, NULL) == 0);
        ordered_capture_event = -2;
    }
}

static int reverse_role(void) {""")
replace("        root_trace_program = p;", r"""        root_trace_program = p;
        reverse_write_path = getenv("GOOSE_ORDERED_REPLAY_CAPTURE");
        if (reverse_write_path) {
            const char *target = getenv("GOOSE_ORDERED_REPLAY_FN");
            SPARSE_REQUIRE(target);
            ordered_capture_target = strtoll(target, NULL, 10);
            SPARSE_REQUIRE(ordered_capture_target > 0);
        }""")
intermediate = output.with_name(output.stem + "-one-page.c")
intermediate.write_text(text)
subprocess.run([sys.executable, granules, intermediate, output], check=True)
intermediate.unlink()
