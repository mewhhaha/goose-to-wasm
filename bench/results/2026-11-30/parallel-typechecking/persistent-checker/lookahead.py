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
Path("lookahead-compiler.c").write_text(source)
