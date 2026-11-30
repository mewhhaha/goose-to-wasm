"""Capture four checker images during a larger sibling probe."""
from pathlib import Path

source = Path("lookahead-compiler.c").read_text()


def insert(anchor, text, after=False):
    global source
    assert source.count(anchor) == 1, anchor
    source = source.replace(anchor, anchor + text if after else text + anchor)


insert("/* A child evaluates a real future callee", Path("capture.c").read_text() + "\n")
insert("        look_state.result = memory;", '\n        relocation_capture("fork", p, c);', after=True)
insert("            look_check(base, p, c, look_state.callee, check, look_state.result);",
       '\n            relocation_capture("worker", p, c);', after=True)
serial = "        look_check(base, p, c, target, check, &look_state.serial);"
insert(serial, '        relocation_capture("ordered-in", p, c);\n')
insert(serial, '\n        relocation_capture("ordered-out", p, c);', after=True)
Path("capture-compiler.c").write_text(source)
