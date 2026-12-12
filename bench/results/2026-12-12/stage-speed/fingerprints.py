"""Instrument a disposable compiler source copy using the existing logical state hashes."""
from pathlib import Path
import sys

results = Path(__file__).resolve().parents[2]
original = (results / "2026-11-14/blot2-lifetimes/tools/instrument.py").read_text()
logical = (results / "2026-11-17/lifetime-compact-reads/tools/logicalfp.py").read_text()
file = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = file.read_text()
# Reuse the hash functions independently of the old pass hook locations.
helpers = original.split("helpers = r'''")[1].split("fn dbg_fingerprint")[0]
body = logical.split("body = '''")[1].split("'''")[0].replace(r"\\n", r"\n")
reads = logical.split("reads = '''")[1].split("'''")[0]
first = logical.split("first = '")[1].split("'")[0]
compact = "summary_reads" in s
body = body.replace("READS", reads if compact else "").replace("FIRST", first if compact else "")
body = body.replace("p: Program&", "p: const Program&")
s = s.replace("import model;", "import model;\nimport os;")
s += helpers + "\nvar dbg_next: i64 = 2000;\n" + body
pos = s.index("\n", s.index("recursive fn life_call("))
s = s[:pos] + """
    if l.frames.len >= dbg_next {
        dbg_next += 2000;
        dbg_fingerprint(p, l, "frames");
    }""" + s[pos:]
for anchor, label in [
    ("        let before = l.revision;\n        if !life_check_roots", "pass_begin"),
    ("    l.settled_global_epoch = l.global_epoch; l.settled_global_refs", "discovered"),
    ("        life_export_provenance(p, l);", "validated"),
]:
    assert s.count(anchor) == 1, anchor
    s = s.replace(anchor, f'    dbg_fingerprint(p, l, "{label}");\n' + anchor)
file.write_text(s)
