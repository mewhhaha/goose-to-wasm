"""Add reasons for loss of a class discovery certificate in an instrumented copy."""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "checker_lifetimes.goose"
s = p.read_text()

def once(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)

once("var graph_typed: i64 = 0;", """var graph_typed: i64 = 0;
var graph_cert_cause: i32[>..] = [];
var graph_first_taint: i64 = 0;
var graph_invalid_callee: i64 = -1;
fn graph_blocked(frame: i64, cause: i64) {
    if graph_mode != 1 || frame < 0 { return; }
    if graph_cert_cause.len <= frame { graph_cert_cause.resize(frame + 1, 0); }
    graph_cert_cause[frame] = cause as i32;
}
fn graph_note_taint(cause: i64) {
    if graph_mode == 1 && graph_first_taint == 0 { graph_first_taint = cause; }
}""")
once("    graph_cause = cause; graph_cause_root = root; graph_cause_writer = -1;",
     "    graph_cause = cause; graph_cause_root = root; graph_cause_writer = -1; graph_invalid_callee = -1;")
once("f.active { graph_reason(1); ok = false; break; }",
     "f.active { graph_reason(1); graph_invalid_callee = cur; ok = false; break; }")
once("    graph_typed = 0;\n}", "    graph_typed = 0; graph_cert_cause.clear(); graph_first_taint = 0;\n}")
once("    changed: bool,\n}\n\nvar graph_mode", "    changed: bool,\n    certificate: i64,\n    first_taint: i64,\n}\n\nvar graph_mode")
once("row.writer, row.ns]", "row.writer, row.ns, row.certificate, row.first_taint]")
once("    var graph_previous_stamp = 0;", "    var previous_taint = 0; var previous_cert: i64 = 0;\n    var graph_previous_stamp = 0;")
once("        graph_start_pass = l.pass; graph_previous_stamp", """        let blocker = if graph_invalid_callee >= 0 { graph_invalid_callee } else { target };
        if blocker < graph_cert_cause.len { previous_cert = graph_cert_cause[blocker]; }
        previous_taint = graph_first_taint; graph_first_taint = 0;
        graph_start_pass = l.pass; graph_previous_stamp""")
once("            l.frames[target].dep_valid = true;\n            l.frames[target].dep_in_rec",
     "            graph_blocked(target, 0);\n            l.frames[target].dep_valid = true;\n            l.frames[target].dep_in_rec")
once("        } else {\n            l.frames[target].dep_valid = false;\n            l.frames[target].dep_clean_pass = -1;\n        }",
     """        } else {
            if graph_mode == 1 {
                var blocker = 1;
                if child_tainted { blocker = 10 + graph_first_taint; }
                else if callee_mid_changed { blocker = 2; }
                else if self_dirty { blocker = 3; }
                else if !sver_ok { blocker = 4; }
                else if body_unsealed { blocker = 5; }
                else if rec1 != 0 { blocker = 6; }
                else if l.global_epoch != glob0 || l.frames[target].class_stored != cs0 { blocker = 7; }
                graph_blocked(target, blocker);
            }
            l.frames[target].dep_valid = false;
            l.frames[target].dep_clean_pass = -1;
        }""")
once("            changed: l.frames[target].dep_change_stamp != graph_previous_stamp });",
     """            changed: l.frames[target].dep_change_stamp != graph_previous_stamp,
            certificate: previous_cert, first_taint: graph_first_taint });
        if previous_taint != 0 { graph_first_taint = previous_taint; }""")
once("l.frames[frame].dep_change_stamp += 1; l.frames[frame].dep_valid = false;",
     "graph_blocked(frame, 20); l.frames[frame].dep_change_stamp += 1; l.frames[frame].dep_valid = false;")
# These are the origins, separate from propagation of a child's taint.
once('if l.island > 0 { l.cls_dep_tainted = true; } }\n                return ihit.result',
     'if l.island > 0 { l.cls_dep_tainted = true; graph_note_taint(1); } }\n                return ihit.result')
once('if l.island > 0 { l.cls_dep_tainted = true; } } var candidates',
     'if l.island > 0 { l.cls_dep_tainted = true; graph_note_taint(1); } } var candidates')
once('l.frames[target].island != l.island { l.cls_dep_tainted = true; }',
     'l.frames[target].island != l.island { l.cls_dep_tainted = true; graph_note_taint(2); }')
once('if l.island > 0 { l.cls_dep_tainted = true; } }\n        return life_mark_slotread',
     'if l.island > 0 { l.cls_dep_tainted = true; graph_note_taint(3); } }\n        return life_mark_slotread')
p.write_text(s)
s = p.read_text()
once("var graph_invalid_callee: i64 = -1;", """var graph_invalid_callee: i64 = -1;
struct GraphDirty {
    cause: i64,
    root: i64,
    writer: i64,
    invalid: i64,
}
var graph_dirty: GraphDirty[>..] = [];
fn graph_remember_dirty(frame: i64) {
    if graph_mode != 1 { return; }
    if graph_dirty.len <= frame { graph_dirty.resize(frame + 1, GraphDirty { cause: 1, root: -1, writer: -1, invalid: -1 }); }
    graph_dirty[frame] = GraphDirty { cause: graph_cause, root: graph_cause_root, writer: graph_cause_writer, invalid: graph_invalid_callee };
}
fn graph_restore_dirty(frame: i64) {
    if graph_mode != 1 { return; }
    if frame >= graph_dirty.len { graph_reason(1); graph_invalid_callee = frame; return; }
    let stored = graph_dirty[frame];
    graph_cause = stored.cause; graph_cause_root = stored.root;
    graph_cause_writer = stored.writer; graph_invalid_callee = stored.invalid;
}""")
once("graph_cert_cause.clear(); graph_first_taint = 0;", "graph_cert_cause.clear(); graph_dirty.clear(); graph_first_taint = 0;")
a = s.index("fn life_class_frame_is_clean(")
b = s.index("\n}", a)
t = s[a:b]
t = t.replace("l.frames[frame].dep_dirty_pass == l.pass { return false; }",
              "l.frames[frame].dep_dirty_pass == l.pass { graph_restore_dirty(frame); return false; }", 1)
t = t.replace("if f.dep_dirty_pass == l.pass || !f.dep_valid || f.active { graph_reason(1); graph_invalid_callee = cur; ok = false; break; }",
              """if f.active { graph_reason(9); ok = false; break; }
        if f.dep_dirty_pass == l.pass { graph_restore_dirty(cur); ok = false; break; }
        if !f.dep_valid { graph_reason(1); graph_invalid_callee = cur; ok = false; break; }""", 1)
t = t.replace("    l.frames[frame].dep_dirty_pass = l.pass;", "    graph_remember_dirty(frame);\n    l.frames[frame].dep_dirty_pass = l.pass;")
s = s[:a] + t + s[b:]
p.write_text(s)
s = p.read_text()
once("var graph_first_taint: i64 = 0;", """var graph_first_taint: i64 = 0;
var graph_first_self: i64 = 0;
fn graph_note_self(cause: i64) {
    if graph_mode == 1 && graph_first_self == 0 { graph_first_self = cause; }
}""")
once("var previous_taint = 0;", "var previous_taint = 0; var previous_self = 0;")
once("previous_taint = graph_first_taint; graph_first_taint = 0;",
     "previous_taint = graph_first_taint; graph_first_taint = 0; previous_self = graph_first_self; graph_first_self = 0;")
once("if previous_taint != 0 { graph_first_taint = previous_taint; }",
     "if previous_taint != 0 { graph_first_taint = previous_taint; } graph_first_self = previous_self;")
once("else if self_dirty { blocker = 3; }", "else if self_dirty { blocker = 30 + graph_first_self; }")
old = "root < l.root_read_act.len && l.root_read_act[root] == l.cls_act { l.cls_self_dirty = true; }"
assert s.count(old) == 2
s = s.replace(old, old.replace("l.cls_self_dirty = true;", "graph_note_self(1); l.cls_self_dirty = true;"))
once("cell < l.cell_read_act.len && l.cell_read_act[cell] == l.cls_act { l.cls_self_dirty = true; }",
     "cell < l.cell_read_act.len && l.cell_read_act[cell] == l.cls_act { graph_note_self(2); l.cls_self_dirty = true; }")
once("if !is_decl && l.discovery && l.cls_act > 0 { l.cls_self_dirty = true; }",
     "if !is_decl && l.discovery && l.cls_act > 0 { graph_note_self(3); l.cls_self_dirty = true; }")
once("if l.discovery && l.island > 0 { l.cls_self_dirty = true; }",
     "if l.discovery && l.island > 0 { graph_note_self(4); l.cls_self_dirty = true; }")
p.write_text(s)
