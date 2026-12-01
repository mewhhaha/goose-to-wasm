#!/usr/bin/env python3
"""Collect buffered timing and allocation events for the complete ordered checker."""
from pathlib import Path
import sys


source, destination = map(Path, sys.argv[1:])
text = source.read_text()
begin = 'static enum { PROFILE_IDLE, PROFILE_ENGINE, PROFILE_DONE } profile_engine;'
end = 'static bool probe_root_specialization(int64_t base, GRef p, GRef c,'
first = text.index(begin)
last = text.index(end, first)
text = text[:first] + Path(__file__).with_name('profile.c').read_text() + '\n' + text[last:]
shutdown = 'static GS_NORETURN void gs_end(int code) {\n    if (!gs_end_first()) gs_park();'
assert text.count(shutdown) == 1
text = text.replace(shutdown, 'static void check_trace_report(void);\n' + shutdown + '\n    check_trace_report();')
destination.write_text(text)
