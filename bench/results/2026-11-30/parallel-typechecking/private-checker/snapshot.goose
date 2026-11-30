// Native-only experiment. Children own a copy-on-write compiler state.
// The ordered parent checks the original program after the probe.
extern fn gt_snapshot_setup(jobs: i64) -> i64;
extern fn gt_snapshot_spawn(slot: i64) -> i64;
extern fn gt_snapshot_count() -> i64;
extern fn gt_snapshot_plan(index: i64) -> i64;
extern fn gt_snapshot_assignment(index: i64, slot_count: i64) -> i64;
extern fn gt_snapshot_offer(node: i64, signature: i64, result: i64);
extern fn gt_snapshot_result(node: i64, ns: i64, nodes: i64, symbols: i64, types: i64, scopes: i64, specs: i64, diagnostics: i64);
extern fn gt_snapshot_body(id: i64, origin: i64);
extern fn gt_snapshot_state(nodes: i64, symbols: i64, types: i64, scopes: i64, specs: i64, diagnostics: i64);
extern fn gt_snapshot_finish(checked: i64);
extern fn gt_snapshot_next() -> i64;
extern fn gt_snapshot_get(field: i64) -> i64;
extern fn gt_snapshot_answer(slot: i64, status: i64);
extern fn gt_snapshot_join();

var snapshot_worker: bool = false;
var snapshot_base_nodes: i64 = 0;
var snapshot_base_types: i64 = 0;

fn check_snapshot_probe(p: Program&, c: Checker&, declarations: i64) {
    if watch_active || p.diagnostics.len > 0 { return; }
    var option: u8[>..] = [];
    if !env("GOOSE_COW_CHECK_PLAN", option) { return; }
    let slots = gt_snapshot_setup(p.jobs);
    if slots <= 0 { return; }
    snapshot_base_nodes = p.nodes.len; snapshot_base_types = p.types.len;
    gt_snapshot_state(p.nodes.len, p.symbols.len, p.types.len, c.scopes.len, c.specializations.len, p.diagnostics.len);
    for slot in 0..slots {
        if gt_snapshot_spawn(slot) == 0 {
            snapshot_worker = true;
            p.jobs = 1;
            var checked = 0;
            for index in 0..gt_snapshot_count() {
                if gt_snapshot_assignment(index, slots) != slot { continue; }
                let id = gt_snapshot_plan(index);
                if id < 0 || id >= snapshot_base_nodes { continue; }
                let f = p.nodes[id];
                if f.kind != N_FUNCTION || f.right < 0 || f.symbol < 0 || f.symbol >= declarations ||
                    p.symbols[f.symbol].owner >= 0 || (f.flags & (F_GENERIC | F_CHECKED | F_DEFERRED)) != 0 { continue; }
                let n0 = p.nodes.len; let s0 = p.symbols.len; let t0 = p.types.len;
                let scope0 = c.scopes.len; let spec0 = c.specializations.len;
                let started = clock_ns();
                check_function(p, c, id);
                let ns = clock_ns() - started;
                gt_snapshot_result(id, ns, p.nodes.len - n0, p.symbols.len - s0, p.types.len - t0,
                    c.scopes.len - scope0, c.specializations.len - spec0, p.diagnostics.len);
                checked += 1;
                if p.diagnostics.len > 0 { break; }
            }
            gt_snapshot_finish(checked);
            return;
        }
    }
    loop {
        let slot = gt_snapshot_next();
        if slot < 0 { break; }
        let id = gt_snapshot_get(0); let signature = gt_snapshot_get(1); let result = gt_snapshot_get(2);
        var accepted = false;
        if id >= 0 && id < p.nodes.len && signature >= 0 && signature < p.types.len {
            accepted = p.nodes[id].type_id == signature && p.types[signature].element == result;
        }
        gt_snapshot_answer(slot, if accepted { 1 } else { 0 });
    }
    gt_snapshot_join();
}
