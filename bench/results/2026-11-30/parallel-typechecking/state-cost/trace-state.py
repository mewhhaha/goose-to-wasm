"""Extend the exclusive checker trace with append-only table growth."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()

def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)

replace("struct CheckCostSample { region: CheckCostRegion, ns: i64 }", """struct CheckCostState {
    nodes: i64 = 0, types: i64 = 0, symbols: i64 = 0, scopes: i64 = 0,
    effects: i64 = 0, specializations: i64 = 0,
}
struct CheckCostSample { region: CheckCostRegion, ns: i64, state: CheckCostState }
var cost_region_state: CheckCostState = CheckCostState {};
fn cost_state(p: Program&, c: Checker&) -> CheckCostState {
    return CheckCostState { nodes: p.nodes.len, types: p.types.len, symbols: p.symbols.len,
        scopes: c.scopes.len, effects: c.effects.len, specializations: c.specializations.len };
}""")
replace("fn cost_region_exchange(next: CheckCostRegion)", "fn cost_region_exchange(next: CheckCostRegion, current: CheckCostState)")
replace("        cost_region_samples.push(CheckCostSample { region: old, ns: now - cost_region_began });",
"""        let base = cost_region_state;
        let delta = CheckCostState { nodes: current.nodes - base.nodes, types: current.types - base.types,
            symbols: current.symbols - base.symbols, scopes: current.scopes - base.scopes,
            effects: current.effects - base.effects, specializations: current.specializations - base.specializations };
        cost_region_samples.push(CheckCostSample { region: old, ns: now - cost_region_began, state: delta });""")
replace("    cost_region = next;", "    cost_region = next; cost_region_state = current;")
replace("fn cost_region_phase(phase: i64)", "fn cost_region_phase(p: Program&, c: Checker&, phase: i64)")
replace("    cost_region_exchange(next);", "    cost_region_exchange(next, cost_state(p, c));")
replace("output.format(row.ns); output.push(10);",
"""output.format(row.ns);
        output.push(32); output.format(row.state.nodes); output.push(32); output.format(row.state.types);
        output.push(32); output.format(row.state.symbols); output.push(32); output.format(row.state.scopes);
        output.push(32); output.format(row.state.effects); output.push(32); output.format(row.state.specializations);
        output.push(10);""")
replace("node: node, phase: 1 }); }", "node: node, phase: 1 }, cost_state(p, c)); }")
replace("if measured { cost_region_exchange(prior_region); }", "if measured { cost_region_exchange(prior_region, cost_state(p, c)); }")
replace("cost_region_phase(2)", "cost_region_phase(p, c, 2)")
replace("cost_region_phase(3)", "cost_region_phase(p, c, 3)")
replace("node: function_node, phase: 0 });", "node: function_node, phase: 0 }, cost_state(p, c));")
replace("if cost_region_enabled { cost_region_exchange(prior_region); }", "if cost_region_enabled { cost_region_exchange(prior_region, cost_state(p, c)); }")
path.write_text(source)
