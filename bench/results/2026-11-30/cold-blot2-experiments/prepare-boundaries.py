"""Add weighted type-check dependencies and member-access counters to a scratch compiler."""
import argparse
from pathlib import Path

from trace import hook, replace


CHECK = """struct BoundaryBody {
    node: i64, parent: i64, start: i64, elapsed: i64 = 0, child: i64 = 0,
}
struct BoundaryCall { caller: i32, callee: i32 }
var boundary_bodies: BoundaryBody[>..] = [];
var boundary_calls: BoundaryCall[>..] = [];
var boundary_current: i64 = -1;
fn boundary_start(node: i64) -> i64 {
    let parent = boundary_current;
    boundary_current = boundary_bodies.len;
    boundary_bodies.push(BoundaryBody { node: node, parent: parent, start: clock_ns() });
    return boundary_current;
}
fn boundary_end(entry: i64) {
    let parent = boundary_bodies[entry].parent;
    let duration = clock_ns() - boundary_bodies[entry].start;
    boundary_bodies[entry].elapsed = duration - boundary_bodies[entry].child;
    if parent >= 0 { boundary_bodies[parent].child += duration; }
    boundary_current = parent;
}
fn boundary_emit() {
    var out: u8[>..] = [];
    for body in boundary_bodies {
        out.append("CHECKBODY "); out.format(body.node); out.push(32); out.format(body.elapsed); out.push(10);
    }
    for edge in boundary_calls {
        out.append("CHECKEDGE "); out.format(edge.caller); out.push(32); out.format(edge.callee); out.push(10);
    }
    write_stderr(out);
}
"""


LIFETIME = """struct MemberCount { accesses: i64 = 0, single_exact: i64 = 0, guarded: i64 = 0 }
var boundary_member: MemberCount[>..] = [];
var boundary_alias: i64[6] = [0; 6];
fn boundary_count(p: Program&, l: Lifetimes&, n: const Node&, owner: i64, places: i64) {
    if n.kind != N_MEMBER || owner < 0 { return; }
    if boundary_member.len == 0 { boundary_member.resize(p.types.len, MemberCount {}); }
    if owner >= boundary_member.len { return; }
    boundary_member[owner].accesses += 1;
    if root_struct_type(p, owner) { boundary_member[owner].guarded += 1; }
    if l.sets[places].count == 1 && l.alts[l.sets[places].first].exact { boundary_member[owner].single_exact += 1; }
}
fn boundary_life_emit(p: Program&) {
    var out: u8[>..] = [];
    out.append("ALIAS");
    for value in boundary_alias { out.push(32); out.format(value); }
    out.push(10);
    for count, id in boundary_member {
        if count.accesses <= 0 { continue; }
        let decl = p.types[id].declaration;
        out.append("MEMBER "); out.format(id); out.push(32);
        out.format(count.accesses); out.push(32); out.format(count.single_exact); out.push(32);
        out.format(count.guarded); out.push(32);
        if decl >= 0 && p.nodes[decl].token >= 0 { out.append(token_text(p, p.nodes[decl].token)); }
        out.push(10);
    }
    write_stderr(out);
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("selfhost", type=Path)
    args = p.parse_args()
    path = args.selfhost / "checker.goose"
    text = path.read_text()
    text = replace(text, "fn check_body_batch_stats(", CHECK + "\nfn check_body_batch_stats(")
    text = hook(text, "fn check_body_batch_stats(p: Program&, c: Checker&) {", "    boundary_emit();")
    text = hook(text, "recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {",
                """    if boundary_current >= 0 && function_node >= 0 {
        boundary_calls.push(BoundaryCall { caller: boundary_bodies[boundary_current].node as i32,
            callee: function_node as i32 });
    }""")
    text = hook(text, "    check_function_syntax(p, c, function_node);",
                """    let boundary_body = boundary_start(function_node);
    defer { boundary_end(boundary_body); }""")
    path.write_text(text)
    path = args.selfhost / "checker_lifetimes.goose"
    text = path.read_text()
    text = replace(text, "fn life_alias(p:", LIFETIME + "\nfn life_alias(p:")
    signature = "fn life_alias(p: Program&, l: Lifetimes&, a: LifeAlt, b: LifeAlt) -> bool {"
    text = hook(text, signature, """    boundary_alias[0] += 1;
    if a.root == b.root { boundary_alias[1] += 1; }
    if a.exact && b.exact { boundary_alias[2] += 1; }
    if a.component >= 0 || b.component >= 0 { boundary_alias[3] += 1; }
    if a.exact && b.exact && a.component >= 0 && b.component >= 0 && a.component != b.component {
        boundary_alias[4] += 1;
    }
    if a.from >= 0 || b.from >= 0 { boundary_alias[5] += 1; }""")
    text = replace(text, "    if n.kind == N_MEMBER && n.symbol >= 0 && root_struct_type(p, owner_type)",
                   "    boundary_count(p, l, n, owner_type, places);\n"
                   "    if n.kind == N_MEMBER && n.symbol >= 0 && root_struct_type(p, owner_type)")
    text = hook(text, "        life_export_provenance(p, l);", "        boundary_life_emit(p);")
    path.write_text(text)


if __name__ == "__main__":
    main()
