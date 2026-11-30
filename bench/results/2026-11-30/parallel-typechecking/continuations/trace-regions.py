"""Add an exclusive trace of ordinary body and call checking in a scratch compiler."""
from pathlib import Path

p = Path("selfhost/checker.goose")
s = p.read_text()


def once(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)


needle = "recursive fn check_call(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {"
once(needle, """// Phase 0 checks ordinary body expressions. Phase 1 checks a call's
// receiver and arguments. Phase 2 chooses and prepares its callee. Phase
// 3 coerces arguments, inserts defaults, and updates caller-visible flow.
struct CheckCostRegion { owner: i64 = -1, node: i64 = -1, phase: i64 = -1 }
struct CheckCostSample { region: CheckCostRegion, ns: i64 }
var cost_region_enabled: bool = false;
var cost_region: CheckCostRegion = CheckCostRegion {};
var cost_region_began: i64 = 0;
var cost_region_samples: CheckCostSample[>..] = [];

fn cost_region_exchange(next: CheckCostRegion) -> CheckCostRegion {
    let old = cost_region;
    let now = clock_ns();
    if old.owner >= 0 {
        cost_region_samples.push(CheckCostSample { region: old, ns: now - cost_region_began });
    }
    cost_region = next;
    cost_region_began = clock_ns();
    return old;
}
fn cost_region_phase(phase: i64) {
    var next = cost_region;
    next.phase = phase;
    cost_region_exchange(next);
}
fn cost_region_emit() {
    var output: u8[>..] = [];
    for row in cost_region_samples {
        output.append("CHECK_REGION "); output.format(row.region.owner); output.push(32);
        output.format(row.region.node); output.push(32);
        output.format(row.region.phase); output.push(32);
        output.format(row.ns); output.push(10);
    }
    write_stderr(output);
}
""" + needle + """
    let measured = cost_region_enabled && cost_region.owner >= 0;
    var prior_region = CheckCostRegion {};
    if measured { prior_region = cost_region_exchange(CheckCostRegion { owner: c.function_node, node: node, phase: 1 }); }
    defer { if measured { cost_region_exchange(prior_region); } }""")
a=s.index(needle)
b=s.index("// Flow facts",a)
body=s[a:b]
for part, addition in [
    ("    var first = -1; var bound_function = false; var via_value = false;", "    if measured { cost_region_phase(2); }\n"),
    ("    // Keep the linked argument list appendable when inserting defaults.", "    if measured { cost_region_phase(3); }\n"),
]:
    assert body.count(part)==1, part
    body=body.replace(part,addition+part)
s=s[:a]+body+s[b:]
once("    check_function_syntax(p, c, function_node);",
     """    var prior_region = CheckCostRegion {};
    if cost_region_enabled {
        prior_region = cost_region_exchange(CheckCostRegion { owner: function_node, node: function_node, phase: 0 });
    }
    defer { if cost_region_enabled { cost_region_exchange(prior_region); } }
    check_function_syntax(p, c, function_node);""")
once("    check_body_batch_stats(p, c);", """    if cost_region_enabled { cost_region_emit(); }
    check_body_batch_stats(p, c);""")
needle="fn check_program_types(p: Program&, declarations_only: bool, scope_parents: i64[>..]&, scope_depths: i64[>..]&,"
start=s.index("{",s.index(needle))+1
s = s[:start]+"""
    var cost_trace_setting: u8[>..] = [];
    cost_region_enabled = env("GOOSE_CHECK_REGION_TRACE", cost_trace_setting);
    cost_region_samples.clear(); cost_region = CheckCostRegion {};
"""+s[start:]
p.write_text(s)
