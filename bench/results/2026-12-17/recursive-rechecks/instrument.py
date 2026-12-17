"""Instrument a disposable source copy for structural and logical checks."""

import subprocess
import sys
from pathlib import Path

results = Path(__file__).resolve().parents[2]
src = Path(sys.argv[1])
file = src / "selfhost/checker_lifetimes.goose"
subprocess.run(
    [sys.executable, results / "2026-12-12/stage-speed/fingerprints.py", src],
    check=True,
)
s = file.read_text()
helper = (
    results / "2026-11-19/lifetime-store-delivery/tools/fingerprint.inc"
).read_text()
# Snapshot 97 stores reads directly in the ordered effect lists.
a = helper.index(" var read: i64 = -1;")
b = helper.index("            if at < 0 { break; }", a)
helper = helper[:a] + "\n        loop {\n" + helper[b:]
helper = (
    helper.replace("p: Program&", "p: const Program&")
    .replace("dbg_", "structural_")
    .replace("LIFEFP", "STATE")
)
# Separate the last caller from the semantic contents of each frame.
helper = helper.replace(
    "hf = structural_mix(hf, frame.parent);",
    "parents = structural_mix(parents, frame.parent);",
)
helper = helper.replace("var hf: u64 = 13;", "var parents: u64 = 13; var hf: u64 = 13;")
helper = helper.replace(
    'structural_kv(out, "bad_exits", bad_exits);',
    'structural_kv(out, "bad_exits", bad_exits); structural_kv(out, "parents", (parents >> 1) as! i64);',
)
s += "\n" + helper
# Force the otherwise size-gated path on the small contracts too.
s = s.replace(
    "let separate_shrinks = large_l1 && use_isl", "let separate_shrinks = use_isl"
)
s = s.replace(
    "        life_export_provenance(p, l);",
    "        life_export_provenance(p, l); structural_proofs(p);",
)
s = s.replace(
    "fn dbg_fingerprint(p: const Program&, l: Lifetimes&, tag: const u8[:]) {",
    """fn dbg_fingerprint(p: const Program&, l: Lifetimes&, tag: const u8[:]) {
    structural_fingerprint(p, l, tag);""",
)
s = s.replace(
    "struct Lifetimes {",
    """struct Lifetimes {
    dbg_bodies: i64 = 0, dbg_seen: bool[>..] = [],""",
)
anchor = "        if !child_tainted && child_min_back >= my_chain && !body_unsealed &&"
assert s.count(anchor) == 1
s = s.replace(
    anchor,
    """        l.dbg_bodies += 1;
        if l.dbg_seen.len <= target { l.dbg_seen.resize(target + 1, false); }
        if l.dbg_seen[target] && (own_changed || scc_changed) {
            var line: u8[>..] = [];
            line.append("CHANGE"); dbg_kv(line,"frame",target); dbg_kv(line,"fn",function_node);
            if own_changed { line.append(" own"); }
            line.push('\\n'); write_stderr(line);
        }
        l.dbg_seen[target] = true;
"""
    + anchor,
)
s = s.replace(
    'out.append("LIFEFP "); out.append(tag);',
    'out.append("LIFEFP "); out.append(tag); dbg_kv(out,"bodies",l.dbg_bodies); dbg_kv(out,"activations",l.activations);',
)
file.write_text(s)
