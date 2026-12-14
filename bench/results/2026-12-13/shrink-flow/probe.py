"""Instrument a disposable source copy for the array lifetime experiments."""

from pathlib import Path
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("copy", type=Path)
parser.add_argument("mode", choices=("summaries", "trace", "force"))
args = parser.parse_args()
root = args.copy.resolve()
path = root / "selfhost/checker_lifetimes.goose"
if (root / ".git").exists() or path.is_symlink() or path.resolve().parents[1] != root:
    parser.error("Use a scratch copy of the compiler sources")
source = path.read_text()


def replace(fragment, value):
    global source
    assert source.count(fragment) == 1, fragment
    source = source.replace(fragment, value)


def insert(fragment, value):
    at = "    " + fragment
    replace(at, value + "\n" + at)


if args.mode == "summaries":
    insert("l.settled_global_epoch = l.global_epoch;", """
    for f,fi in l.frames {
        print("F ",fi," ",f.function_node," ",f.class_base," ",f.class_count," ",f.assume_count," ",f.recursive_call as i64," ",f.class_stored);
        var ei=f.first_summary;
        while ei>=0 {
            let e=l.effects[ei];
            print("S ",fi," ",e.kind," ",e.field," ",e.value.type_id," ",e.cell," ",e.value.element_array," ",e.value.readonly as i64," ",e.node);
            let sets = [e.places, e.value.place, e.value.contents, e.value.refs, e.value.self_pools, e.value.relative_roots];
            for group, id in sets {
                var ai=l.sets[group].first;
                while ai>=0 {
                    let x=l.alts[ai];ai=x.next;
                    print("X ",id," ",x.root," ",x.from," ",x.exact as i64," ",x.byteview as i64," ",x.slotread as i64," ",x.target_type," ",x.component," ",x.bound);
                }
            }
            ei=e.next;
        }
    }
    for r,ri in l.roots {
        let c=l.class_roots[r.class_root];
        print("R ",ri," ",r.symbol," ",r.frame," ",r.node," ",r.type_id," ",r.gcell," ",r.class_frame," ",r.param_frame," ",c.class_index," ",c.class_parent," ",c.class_type," ",c.class_level," ",c.class_pointee," ",c.class_mask);
    }
""")
else:
    if args.mode == "force":
        replace("let separate_shrinks = large_l1 &&", "let separate_shrinks =")
    insert("l.defer_shrinks = separate_shrinks;", '    if separate_shrinks { print("FLOW start"); }')
    insert("l.settled_global_epoch = l.global_epoch;", '    if separate_shrinks { print("FLOW propagated"); }')
    insert("    life_export_provenance(p, l);", '        if separate_shrinks { print("FLOW accepted"); }')
    insert("var batch: i32[>..] = [];\n    var pending:", "    var changes: i64 = 0; var back = 0;")
    insert("            let ix = l.changed_shrink;", "                changes += 1; if cs.active { back += 1; }")
    insert(
        "l.frame = frame; l.island = island; l.closing_shrinks = false;",
        '    if head < 0 && pending.len > 0 { print("FLOW joined ", changes, " ", back); }',
    )

path.write_text(source)
