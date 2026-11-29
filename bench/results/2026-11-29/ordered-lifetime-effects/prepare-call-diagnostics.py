"""Report the first differing shadow record from the whole-call probe."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selfhost", type=Path)
    args = parser.parse_args()
    path = args.selfhost / "checker_lifetimes.goose"
    source = path.read_text()

    def replace(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    replace("fn call_region_reject(index: i64) {", """var call_mismatch_dumps: i64 = 0;
var call_last_reject: i64 = 0;

fn call_region_reject(index: i64) {""")
    replace("    call_region_counts[index] += 1;", "    call_region_counts[index] += 1;\n    call_last_reject = index;")
    replace("call_region_callees = 0; call_region_used_held = false;",
            "call_region_callees = 0; call_region_used_held = false; call_last_reject = 0;")
    replace("fn region_finish(l: Lifetimes&,", """fn call_dump_read(out: u8[>..]&, read: const RegionRead&) {
    dbg_kv(out, "kind", read.kind);
    dbg_kv(out, "id", read.id);
    dbg_kv(out, "first", read.first);
    dbg_kv(out, "second", read.second);
}
fn call_dump_mismatch(l: Lifetimes&, a: const RegionAttempt&, key: i64, value: LifeValue, admissible: bool) {
    if call_mismatch_dumps >= 8 { return; }
    call_mismatch_dumps += 1;
    let plan = region_plans[a.slot];
    var out: u8[>..] = [];
    out.append("CALLDIVERGE");
    dbg_kv(out, "pass", l.pass);
    dbg_kv(out, "frame", l.frame);
    dbg_kv(out, "function", l.frames[l.frame].function_node);
    dbg_kv(out, "site", key);
    dbg_kv(out, "admitted", if admissible { 1 } else { 0 });
    dbg_kv(out, "invalid", if region_invalid { 1 } else { 0 });
    dbg_kv(out, "reject", call_last_reject);
    dbg_kv(out, "equal_result", if life_value_same(l, plan.result, value) { 1 } else { 0 });
    dbg_kv(out, "expected_count", plan.count);
    dbg_kv(out, "ordinary_count", region_current.len);
    dbg_kv(out, "revision_delta", l.revision - a.revision);
    dbg_kv(out, "offer_delta", l.offer_count - a.offers);
    dbg_kv(out, "callee_delta", l.dep_callee_stack.len - a.callees);
    for i in 0..min(plan.count as i64, region_current.len) {
        let old = region_reads[(plan.first as i64) + i]; let now = region_current[i];
        if old.kind != now.kind || old.id != now.id || old.first != now.first || old.second != now.second {
            dbg_kv(out, "operation", i);
            out.append(" recorded"); call_dump_read(out, old);
            out.append(" ordinary"); call_dump_read(out, now);
            break;
        }
    }
    out.push('\\n'); write_stderr(out);
}

fn region_finish(l: Lifetimes&,""")
    replace("        if !admissible || !region_matches(l, region_plans[a.slot], out) { region_counts[a.count_base + 4] += 1; }",
            """        if !admissible || !region_matches(l, region_plans[a.slot], out) {
            region_counts[a.count_base + 4] += 1;
            if kind == 3 { call_dump_mismatch(l, a, key, out, admissible); }
        }""")
    path.write_text(source)


if __name__ == "__main__":
    main()
