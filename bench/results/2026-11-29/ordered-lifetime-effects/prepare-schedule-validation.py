"""Attribute the cost moved from discovery into validation."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selfhost", type=Path)
    parser.add_argument("--entries", action="store_true")
    args = parser.parse_args()
    path = args.selfhost / "checker_lifetimes.goose"
    source = path.read_text()

    def replace(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    replace("var schedule_active = false;", """var schedule_active = false;
var schedule_validation = false;
var schedule_advance = false;
var schedule_forget: i64 = 0;
var schedule_checks: i64 = 0;
var schedule_bodies: i64 = 0;
var schedule_replays: i64 = 0;""")
    replace("    schedule_text.clear();\n}", """    schedule_text.clear();
    schedule_validation = false;
    schedule_checks = 0; schedule_bodies = 0; schedule_replays = 0;
    buf.clear(); schedule_advance = env("GOOSE_SCHEDULE_ADVANCE", buf);
    buf.clear(); schedule_forget = 0;
    if env("GOOSE_SCHEDULE_FORGET", buf) {
        if same_bytes(buf, "assumptions") { schedule_forget = 1; }
        else if same_bytes(buf, "maps") { schedule_forget = 2; }
        else if same_bytes(buf, "typed") { schedule_forget = 3; }
    }
}
fn schedule_before_validation(l: Lifetimes&) {
    if !schedule_active { return; }
    schedule_validation = true;
    if schedule_advance { l.pass += 1; }
    if schedule_forget == 1 {
        for i in 0..l.call_sigs.len { l.call_sigs[i].checked_assumes = -1; }
    } else if schedule_forget == 2 {
        l.map_memo.clear();
    } else if schedule_forget == 3 {
        let size = l.typed_held_memo.len;
        l.typed_held_memo.clear(); l.typed_held_memo.resize(size, LifeTypedHeldMemo {});
    }
}
fn schedule_after_validation(elapsed: i64) {
    schedule_text.append("SCHEDULEVALIDATION");
    dbg_kv(schedule_text, "elapsed_ns", elapsed);
    dbg_kv(schedule_text, "assumption_checks", schedule_checks);
    dbg_kv(schedule_text, "body_entries", schedule_bodies);
    dbg_kv(schedule_text, "effect_replays", schedule_replays);
    schedule_text.push('\\n');
    schedule_validation = false;
}""")
    replace("recursive fn life_class_eval(p: Program&, l: Lifetimes&, target: i64, sets: i64) {",
            "recursive fn life_class_eval(p: Program&, l: Lifetimes&, target: i64, sets: i64) {\n"
            "    if schedule_validation { schedule_bodies += 1; }")
    replace("            life_class_check(p, l, target, c.sets, min_ver);",
            "            if schedule_validation { schedule_checks += 1; }\n"
            "            life_class_check(p, l, target, c.sets, min_ver);")
    replace("            life_replay(p, l, target, l.discovery || back_edge, m, call);",
            "            if schedule_validation { schedule_replays += 1; }\n"
            "            life_replay(p, l, target, l.discovery || back_edge, m, call);")
    replace("l.global_live_epoch = 1; l.gcell_any_val_epoch = 1; l.held_epoch += 1;\n    if !life_check_roots",
            """l.global_live_epoch = 1; l.gcell_any_val_epoch = 1; l.held_epoch += 1;
    schedule_before_validation(l);
    let validation_start = if schedule_active { clock_ns() } else { 0 };
    if !life_check_roots""")
    replace('    if ordered_fingerprints { dbg_fingerprint(p, l, "validated"); }',
            '''    if schedule_active { schedule_after_validation(clock_ns() - validation_start); }
    if ordered_fingerprints { dbg_fingerprint(p, l, "validated"); }''')
    if args.entries:
        replace("    if schedule_validation { schedule_bodies += 1; }",
                """    if schedule_validation { schedule_bodies += 1; }
    if schedule_trace && (schedule_validation || l.pass >= schedule_first) {
        schedule_text.append("SCHEDULEENTER");
        dbg_kv(schedule_text, "validation", if schedule_validation { 1 } else { 0 });
        dbg_kv(schedule_text, "pass", l.pass);
        dbg_kv(schedule_text, "frame", target);
        dbg_kv(schedule_text, "function", l.frames[target].function_node);
        schedule_text.push('\\n');
    }""")
    path.write_text(source)


if __name__ == "__main__":
    main()
