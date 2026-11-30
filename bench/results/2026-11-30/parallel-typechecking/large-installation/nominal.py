"""Trace nominal layout allocations separately from the enclosing body."""
from pathlib import Path

p = Path("selfhost/checker.goose")
source = p.read_text()
start = source.index("recursive fn check_nominal_instance(")
end = source.index("\nfn check_addressable",start)
body = source[start:end]
before = "    let saved_chain = c.type_chain; check_push_type_chain(c, declaration);"
after = """    c.scope = saved; c.inference_depth -= 1;
    return ty;"""
assert body.count(before) == body.count(after) == 1
body = body.replace(before, """    let trace_nominal = gt_owner_active();
    if trace_nominal { check_owner_event(p, c, 7, declaration); }
""" + before)
body = body.replace(after, """    if trace_nominal { check_owner_event(p, c, 8, copy); }
""" + after)
p.write_text(source[:start] + body + source[end:])

p = Path("analyze-ownership.py")
source = p.read_text()
assert source.count("if kind in (1, 3, 5):") == 1
p.write_text(source.replace("if kind in (1, 3, 5):", "if kind in (1, 3, 5, 7):"))
