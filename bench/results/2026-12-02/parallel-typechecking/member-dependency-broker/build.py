#!/usr/bin/env python3
"""Insert a bounded dependency broker into the ordered member observer."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static FirstMemberStamp first_member_enter(GRef p, GRef c, int64_t fn);"
substitute(anchor, """typedef struct {
    int slot;
    int64_t base, fn, diagnostics, warnings;
    GRef p, c;
} MemberGateFrame;
static bool member_gate_begin(MemberGateFrame *, int64_t, GRef, GRef, int64_t);
static void member_gate_finish(MemberGateFrame *);
""" + anchor)
anchor = "member_stamp.base = g_base;"
substitute(anchor, anchor + """
MemberGateFrame gate_frame __attribute__((cleanup(member_gate_finish))) = {0};
if (member_gate_begin(&gate_frame, g_base, g_s9538, g_s9539, g_s9540)) return;""")
anchor = "static bool return_receipt_selected(int64_t token) {"
substitute(anchor, "static bool member_route_active, member_partial_receipt;\n" + anchor + "\n    if (member_route_active) return true;")
substitute("    } else if (!(flags & 256) || type < 0 || type >= view.types.len) {",
           "    } else if ((!(flags & 256) && !member_partial_receipt) || type < 0 || type >= view.types.len) {")
substitute("    packet[2] = cell32(node, 20);\n    packet[3] = flags;",
           "    packet[2] = cell32(node, 20);\n    packet[3] = member_partial_receipt ? flags | 256 : flags;")
anchor = "static pid_t first_member_fork(int64_t base, GRef p, GRef c, LeaseCheck check, bool at_return) {"
helper = Path(__file__).with_name("broker.c").read_text()
substitute(anchor, helper + "\n" + anchor)
anchor = '    uint64_t start = first_delta_ns();\n    pid_t pid = fork();\n    if (pid != 0) {\n        fprintf(stderr, "LIVE_MEMBER_FORK'
substitute(anchor, "    if (at_return && !member_broker_start(base, p, c)) return 0;\n" + anchor)
substitute("        check(base, p, c, 244625);\n        check(base, p, c, 286275);",
           "        if (!member_broker || !member_broker->partial) {\n"
           "            check(base, p, c, 244625);\n"
           "            check(base, p, c, 286275);\n"
           "        }")
anchor = "    first_member_reap(first_member_pid);\n    first_member_pid = 0;"
substitute(anchor, anchor + "\n    member_broker_close();")
args.output.write_text(source)
