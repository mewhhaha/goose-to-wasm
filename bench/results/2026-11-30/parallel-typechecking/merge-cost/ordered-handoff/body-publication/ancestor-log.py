#!/usr/bin/env python3
"""Emit each ancestor trace line in one write across concurrent processes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "static void native_owner_finish(GRef p, GRef c, int side) {",
    """static void report_owner_ancestors(const char *tag, const OwnedTape *t) {
    // POSIX serializes writes no larger than PIPE_BUF. Trace fragments on
    // stderr could otherwise be mistaken for compiler diagnostics.
    char line[PIPE_BUF];
    int used = snprintf(line, sizeof line, "%s %d", tag, t->depth);
    for (int32_t i = t->depth; i > 0; --i) {
        if (sizeof line - (size_t)used < 32) {
            memcpy(line + used, " ...", 4);
            used += 4;
            break;
        }
        used += snprintf(line + used, sizeof line - (size_t)used, " %" PRId64,
                         t->events[t->stack[i - 1]].function);
    }
    line[used++] = '\\n';
    ssize_t sent;
    do { sent = write(STDERR_FILENO, line, (size_t)used); } while (sent < 0 && errno == EINTR);
}

static void native_owner_finish(GRef p, GRef c, int side) {""",
)
replace(
    '        fprintf(stderr, "LIVE_OPEN_ANCESTORS %d", t->depth);',
    '        report_owner_ancestors("LIVE_OPEN_ANCESTORS", t);',
)
replace(
    '        fprintf(stderr, "LIVE_CHECKPOINT_ANCESTORS %d", t->depth);',
    '        report_owner_ancestors("LIVE_CHECKPOINT_ANCESTORS", t);',
)
old = '            fprintf(stderr, " %" PRId64, event->function);\n'
assert source.count(old) == 2
source = source.replace(old, "")
old = "        fputc('\\n', stderr);"
start = source.index("static void native_owner_finish(")
end = source.index("    assert(t->depth == 0);", start)
body = source[start:end]
assert body.count(old) == 2
source = source[:start] + body.replace(old + "\n", "") + source[end:]
args.output.write_text(source)
