"""Record and replay stable same-input leaf activations in the chosen discovery pass."""
import argparse
from pathlib import Path
import re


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

    replace("fn schedule_integer(", Path(__file__).with_name("schedule-tape.inc").read_text() + "\nfn schedule_integer(")
    replace("    schedule_trace = schedule_active && same_bytes(buf, \"trace\");",
            "    schedule_trace = schedule_active && same_bytes(buf, \"trace\");\n    tape_init(buf);")
    replace("fn schedule_emit() {", "fn schedule_emit() {\n    tape_emit();")
    replace("recursive fn life_class_eval(p: Program&, l: Lifetimes&, target: i64, sets: i64) {",
            "recursive fn life_class_eval(p: Program&, l: Lifetimes&, target: i64, sets: i64) {\n"
            "    if tape_frame >= 0 { tape_blocked = true; tape_frame = -1; }")
    replace("    life_eval(p, l, p.nodes[function_node].right, l.frames[target].class_destination, l.frames[target].selected_result);",
            """    let tape = tape_start_body(l, target);
    if !tape_execute(l, tape) {
        life_eval(p, l, p.nodes[function_node].right, l.frames[target].class_destination, l.frames[target].selected_result);
        tape_record(l, tape);
    }
    if tape.id >= 0 { tape_frame = -1; }""")
    replace("    if l.cells[cell].live == live { return; }",
            "    if l.cells[cell].live == live { return; }\n"
            "    if tape_frame >= 0 { tape_op(l, 1, cell, if live { 1 } else { 0 }); }")
    replace("    let is_top_conc = lexical", "    if tape_frame >= 0 { tape_blocked = true; }\n    let is_top_conc = lexical")
    replace("        l.frames[target].checked_revision = l.pass;\n        evaluate = false;",
            "        if tape_frame >= 0 { tape_op(l, 3, target, 0); }\n"
            "        l.frames[target].checked_revision = l.pass;\n        evaluate = false;")
    replace("        l.cells[cell].committed = false; l.cells[cell].initial = 0;",
            "        if tape_frame >= 0 { tape_op(l, 5, cell, -1, 0); }\n"
            "        l.cells[cell].committed = false; l.cells[cell].initial = 0;")
    replace("                l.cells[cell].committed = true; l.cells[cell].depth = depth as i32; l.cells[cell].initial = sources as i32;",
            "                if tape_frame >= 0 { tape_op(l, 5, cell, depth, sources); }\n"
            "                l.cells[cell].committed = true; l.cells[cell].depth = depth as i32; l.cells[cell].initial = sources as i32;")
    source = re.sub(r"l\.cells\[(\w+)\]\.initialized = true;",
                    r"if tape_frame >= 0 { tape_op(l, 4, \1, 1); } l.cells[\1].initialized = true;", source)
    # Include the writes made directly during discovery without a
    # lifetime epoch bump. The normal setters retain their own handling.
    replace("        l.roots[root].live_contents = joined;",
            "        if tape_frame >= 0 && l.roots[root].live_contents != joined { tape_op(l, 2, root, joined); }\n"
            "        l.roots[root].live_contents = joined;")
    for cell in ("cell", "pat_cell"):
        stmt = f"else if l.roots[l.cells[{cell}].root].frame > 0 {{ l.roots[l.cells[{cell}].root].live_contents = 0; }}"
        replace(stmt, f"""else if l.roots[l.cells[{cell}].root].frame > 0 {{
                    let root = l.cells[{cell}].root;
                    if tape_frame >= 0 && l.roots[root].live_contents != 0 {{ tape_op(l, 2, root, 0); }}
                    l.roots[root].live_contents = 0;
                }}""")
    # The loop postlude uses direct live contents restoration too.
    replace("                    l.roots[cell.root].live_contents = l.roots[cell.root].contents;",
            """                    if tape_frame >= 0 && l.roots[cell.root].live_contents != l.roots[cell.root].contents {
                        tape_op(l, 2, cell.root, l.roots[cell.root].contents);
                    }
                    l.roots[cell.root].live_contents = l.roots[cell.root].contents;""")
    path.write_text(source)


if __name__ == "__main__":
    main()
