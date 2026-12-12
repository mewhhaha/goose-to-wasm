"""Apply the transport only to top-level thread arguments in the generator."""
from pathlib import Path


def modify(work):
    path = Path("selfhost/codegen.goose")
    text = (work / "frozen" / path).read_text()
    for before, after in [
        ('return "thread_spawn";', 'return "thread_tables";'),
        ("cg_wire_size(p, m, f, fty, val, cg_aggregate(p, fty), total, node);",
         "cg_wire_add_i64(f, total, 16);"),
        ("cg_wire_write(p, m, f, fty, val, cg_aggregate(p, fty), cursor, node);",
         "cg_table_send(p, m, f, fty, val, cursor, node);"),
        ("cg_wire_read(p, m, f, fty, slot, existing, cursor, fn_node);",
         "cg_table_receive(p, m, f, fty, slot, cursor, fn_node);"),
    ]:
        if text.count(before) != 1:
            raise ValueError(before)
        if before.startswith("cg_wire"):
            after = "if cg_table_argument(p, m, fty) { " + after + " } else { " + before + " }"
        text = text.replace(before, after)
    (work / "generator" / path).write_text(text + "\n" + Path(__file__).with_name("tables.goose").read_text())
