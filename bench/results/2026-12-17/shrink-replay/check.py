"""Instrument a disposable source copy and verify each cached local proof."""

import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
src = Path(sys.argv[1])
subprocess.run(
    [sys.executable, here.parent / "recursive-rechecks/instrument.py", src], check=True
)
file = src / "selfhost/checker_lifetimes.goose"
s = file.read_text()


def sub(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


sub(
    "struct Lifetimes {",
    """struct Lifetimes {
    probe_plain: bool = false, probe_hits: i64 = 0, probe_multi: i64 = 0,
    probe_global: i64 = 0, probe_types: i64 = 0, probe_bad: i64 = 0,
    probe_full: i64 = 0, probe_shrink: i64 = 0,
""",
)
sub(
    "                    life_shrink(p, l, node, v);",
    """                    l.probe_plain = true; l.probe_shrink += 1;
                    life_shrink(p, l, node, v);
                    l.probe_plain = false;""",
)
sub(
    "life_clean_repeat(p, l, given_receiver) { l.offer_count += 1; return; }",
    """life_clean_repeat(p, l, given_receiver) {
        if l.probe_plain {
            l.probe_hits += 1;
            let ps = l.sets[given_receiver.place];
            if ps.count > 1 { l.probe_multi += 1; }
            else if ps.count == 1 {
                let sym = l.roots[l.alts[ps.first].root].symbol;
                if sym >= 0 && (p.symbols[sym].flags & S_GLOBAL) != 0 { l.probe_global += 1; }
            }
        }
        l.offer_count += 1; return;
    }""",
)
sub(
    "fn life_disjoint_locals(p: const Program&, l: Lifetimes&, array: const Type&) -> bool {",
    """fn life_disjoint_locals(p: const Program&, l: Lifetimes&, array: const Type&) -> bool {
    if l.probe_plain { l.probe_full += 1; }""",
)
if "fn life_disjoint_cached(" in s:
    sub(
        "prev.byte_contents == l.any_byteview_contents { return true; }",
        """prev.byte_contents == l.any_byteview_contents {
        if l.probe_plain { l.probe_types += 1; }
        if !life_disjoint_locals(p, l, array) { l.probe_bad += 1; }
        return true;
    }""",
    )
sub(
    "    structural_fingerprint(p, l, tag);",
    """    structural_fingerprint(p, l, tag);
    var stats: u8[>..] = []; stats.append("REPLAY "); stats.append(tag);
    dbg_kv(stats,"plain",l.probe_shrink); dbg_kv(stats,"hits",l.probe_hits);
    dbg_kv(stats,"multi",l.probe_multi); dbg_kv(stats,"global",l.probe_global);
    dbg_kv(stats,"types",l.probe_types); dbg_kv(stats,"bad",l.probe_bad);
    dbg_kv(stats,"checks",l.probe_full); stats.push('\\n'); write_stderr(stats);""",
)
file.write_text(s)
