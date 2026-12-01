#!/usr/bin/env python3
"""Use the first-touch plan instead of copying every previously selected page."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
anchor = 'static bool checkout_snapshot(Checkout *task, GRef p, GRef c) {'
assert text.count(anchor) == 1
text = text.replace(anchor, Path(__file__).with_name('project.c').read_text() + '\n' + anchor)
active = '!checkout_apply_plan(task) || !checkout_file(task, (int)task->program.P_jobs)'
assert text.count(active) == 1
text = text.replace(active, '!checkout_apply_plan(task) || !checkout_project_pages(task) ||\n'
                    '        !checkout_file(task, (int)task->program.P_jobs)')
target.write_text(text)
