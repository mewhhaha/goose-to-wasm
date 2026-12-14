"""Instrument a disposable source copy. Counts include cache misses only."""

from pathlib import Path
import sys

path = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = path.read_text()
variables = ("local_queries", "local_nodes", "global_queries", "global_nodes")
for name, prefix in (("life_reads_miss", "local"), ("life_body_build_one", "global")):
    begin = s.index(f"fn {name}(")
    end = s.index("\nfn ", begin + 1)
    body = s[begin:end]
    tail = "l.body_work.resize(wbase);"
    assert body.count(tail) == 1
    body = body.replace(tail, f"{prefix}_queries += 1; {prefix}_nodes += at - wbase; {tail}")
    s = s[:begin] + body + s[end:]
hook = "        life_export_provenance(p, l);"
assert s.count(hook) == 1
s = "".join(f"var {key}: i64 = 0;\n" for key in variables) + s
s = s.replace(hook, "".join(f'        print("{key} ", {key});\n' for key in variables) + hook)
path.write_text(s)
