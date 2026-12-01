#!/usr/bin/env python3
"""Write a checkpoint timing line in one operation across processes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

first = source.index('    fprintf(stderr, "LOOK_%s ')
last = source.index('    if (brief_look) return;', first)
old = source[first:last]
assert old.count('fprintf(stderr') == 3 and 'work->growth[i]' in old
new = """    char line[512];
    _Static_assert(sizeof line <= PIPE_BUF, "atomic timing trace");
    int n = snprintf(line, sizeof line, "LOOK_%s %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64,
                     name, work->began, work->ended, work->caller, work->flag_bits);
    for (int i = 0; i < LOOK_COLS; ++i)
        n += snprintf(line + n, sizeof line - (size_t)n, " %" PRId64, work->before[i]);
    for (int i = 0; i < LOOK_COLS; ++i)
        n += snprintf(line + n, sizeof line - (size_t)n, " %" PRId64, work->growth[i]);
    line[n++] = '\\n';
    ssize_t sent;
    do { sent = write(STDERR_FILENO, line, (size_t)n); } while (sent < 0 && errno == EINTR);
"""
args.output.write_text(source[:first] + new + source[last:])
