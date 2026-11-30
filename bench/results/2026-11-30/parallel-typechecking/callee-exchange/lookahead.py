"""Measure an uncommitted future callee while the coordinator advances."""
from pathlib import Path

path = Path("leased.c")
source = path.read_text()
point = """static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                                  LeaseCheck check) {
    if (lease_active || delta_child) return 0;"""
assert source.count(point) == 1
source = source.replace(point, Path("lookahead.c").read_text() + "\n" + point + """
    int64_t ahead = lookahead(base, p, c, node, target, check);
    if (ahead != 0) return ahead;""")
for anchor, addition in [
    ("        g_cpool_shutdown();", "        peer_create(look_state.callee, target, look_len(((DeltaProgram *)g_address(p))->f11));\n"),
    ("        look_check(base, p, c, target, check, &look_state.predecessor);",
     "\n        peer_producer_complete();"),
    ("        look_print(\"PREDECESSOR\", &look_state.predecessor);", "        peer_complete();\n"),
]:
    at = source.index(anchor, source.index("static int64_t lookahead("))
    if addition.startswith("\n"):
        at += len(anchor)
    source = source[:at] + addition + source[at:]
start = source.index("/* A child evaluates a real future callee")
source = source[:start] + Path("peer.c").read_text() + "\n" + source[start:]
Path("lookahead-compiler.c").write_text(source)
