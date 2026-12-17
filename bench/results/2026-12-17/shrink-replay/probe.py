"""Collect replay guard outcomes without changing which path is taken."""

import sys
from pathlib import Path

file = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = file.read_text()
results = Path(__file__).resolve().parents[2]
helpers = (
    (results / "2026-11-19/lifetime-store-delivery/tools/fingerprint.inc")
    .read_text()
    .split("fn dbg_mix")[0]
)
s = s.replace("import model;", "import model;\nimport os;") + helpers


def sub(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)


sub(
    "struct Lifetimes {",
    """struct Lifetimes {
    probe_id: i64 = 0, probe_type: i64 = -1, probe_path: i64 = 0, probe_local: i64 = -1,
    probe_clean: i64 = 0, probe_seat: i64 = -1, probe_place: i64 = -1,
""",
)
sub(
    "    l.replaying_effects = true;",
    "    l.replaying_effects = true; l.probe_id += 1;",
)
sub(
    "                    life_shrink(p, l, node, v);",
    """                    l.probe_type = ty; l.probe_path = 0; l.probe_local = -1; l.probe_clean = 0; l.probe_seat = -1; l.probe_place = -1;
                    let here = l.frame;
                    let last = l.frames[here].last_effect;
                    life_shrink(p, l, node, v);
                    var log: u8[>..] = [];
                    log.append("SH");
                    dbg_kv(log,"replay",l.probe_id);
                    dbg_kv(log,"frame",here); dbg_kv(log,"act",l.frames[here].activation);
                    dbg_kv(log,"callee",frame); dbg_kv(log,"signature",m.serial);
                    dbg_kv(log,"effect",at); dbg_kv(log,"type",ty);
                    dbg_kv(log,"mapped",places); dbg_kv(log,"candidate",l.probe_seat); dbg_kv(log,"place",l.probe_place);
                    dbg_kv(log,"reason",l.probe_clean); dbg_kv(log,"path",l.probe_path);
                    dbg_kv(log,"local",l.probe_local);
                    dbg_kv(log,"growth",l.frames[here].local_grow_epoch); dbg_kv(log,"global",l.global_live_epoch);
                    dbg_kv(log,"barrier",l.frames[here].last_shrink_barrier);
                    dbg_kv(log,"live",l.live_epoch); dbg_kv(log,"held",l.held_epoch); dbg_kv(log,"stored",l.frames[here].stored_version);
                    dbg_kv(log,"rec",l.recursion_epoch);
                    dbg_kv(log,"holds",l.hold_count - l.hold_floor);
                    if last != l.frames[here].last_effect { log.append(" added=1"); }
                    if l.any_byteview_contents { log.append(" byte=1"); }
                    if l.frames[frame].val_shrinks_only { log.append(" only=1"); }
                    log.push('\\n'); write_stderr(log);
                    l.probe_type = -1;""",
)
a = s.index("fn life_clean_repeat(")
b = s.index("// Only local holders", a)
func = s[a:b]
func = func.replace(
    "    if l.shrink_clean.len",
    "    l.probe_seat = value.place;\n    if l.shrink_clean.len",
)
func = func.replace(
    "!entry.all || entry.place != value.place || entry.type_id != value.type_id || entry.frame != l.frame",
    "entry.place != value.place || entry.type_id != value.type_id || entry.frame != l.frame",
)
func = func.replace(
    "    let frame: const LifeFrame&",
    "    if !entry.all { l.probe_clean = 8; return false; }\n    let frame: const LifeFrame&",
)
func = func.replace(
    "if entry.act != frame.activation || entry.epoch != frame.local_grow_epoch || entry.g_epoch != l.global_live_epoch ||",
    """if entry.act != frame.activation { l.probe_clean = 9; return false; }
    if entry.epoch != frame.local_grow_epoch { l.probe_clean = 10; return false; }
    if entry.g_epoch != l.global_live_epoch { l.probe_clean = 11; return false; }
    if""",
)
for i in range(1, 7):
    func = func.replace(
        "{ return false; }", "{ l.probe_clean = " + str(i) + "; return false; }", 1
    )
func = func.replace("    return elem >= 0", "    l.probe_clean = 12; return elem >= 0")
s = s[:a] + func + s[b:]
sub(
    "life_clean_repeat(p, l, given_receiver) { l.offer_count",
    "life_clean_repeat(p, l, given_receiver) { l.probe_clean = 7; l.offer_count",
)
sub(
    "    if receiver.place == 0 { return; }\n    if !l.types_frozen",
    "    l.probe_place = receiver.place;\n    if receiver.place == 0 { return; }\n    if !l.types_frozen",
)
sub(
    "    let checked_globals = life_note_global_shrinks",
    "    l.probe_path = 1;\n    let checked_globals = life_note_global_shrinks",
)
sub(
    "    if cacheable {\n        if l.shrink_clean.len",
    "    l.probe_path = 2;\n    if cacheable {\n        if l.shrink_clean.len",
)
sub(
    "fn life_disjoint_locals(p: const Program&, l: Lifetimes&, array: const Type&) -> bool {",
    """fn life_disjoint_locals(p: const Program&, l: Lifetimes&, array: const Type&) -> bool {
    l.probe_local = 0;""",
)
sub(
    "life_disjoint_locals(p, l, array) {",
    "life_disjoint_locals(p, l, array) {\n        l.probe_local = 1; l.probe_path = 3;",
)
sub(
    "    if cacheable && !l.shrink_future_ready",
    "    l.probe_path = 4;\n    if cacheable && !l.shrink_future_ready",
)
file.write_text(s)
