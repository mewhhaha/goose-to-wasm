#!/usr/bin/env python3
"""Write coordinator and speculative diagnostics as complete pipe records."""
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
    """    fprintf(stderr, "LOOK_%s %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64,
            name, work->began, work->ended, work->caller, work->flag_bits);
    for (int i = 0; i < LOOK_COLS; ++i) fprintf(stderr, " %" PRId64, work->before[i]);
    for (int i = 0; i < LOOK_COLS; ++i) fprintf(stderr, " %" PRId64, work->growth[i]);
    putc('\\n', stderr);""",
    """    char line[PIPE_BUF];
    int written = snprintf(line, sizeof line, "LOOK_%s %" PRIu64 " %" PRIu64 " %" PRId64
                           " %" PRId64, name, work->began, work->ended, work->caller,
                           work->flag_bits);
    SPARSE_REQUIRE(written > 0 && (size_t)written < sizeof line);
    for (int i = 0; i < 2 * LOOK_COLS; ++i) {
        const int64_t value = i < LOOK_COLS ? work->before[i] : work->growth[i - LOOK_COLS];
        int n = snprintf(line + written, sizeof line - (size_t)written, " %" PRId64, value);
        SPARSE_REQUIRE(n > 0 && (size_t)n + 1 < sizeof line - (size_t)written);
        written += n;
    }
    line[written++] = '\\n';
    SPARSE_REQUIRE(write(STDERR_FILENO, line, (size_t)written) == written);""",
)
replace(
    """            fprintf(stderr, "LIVE_BUILD_DESC_DIAGNOSTIC %" PRId64 " %s\\n",
                    cell64(row, 0), description);""",
    """            char line[PIPE_BUF];
            int written = snprintf(line, sizeof line, "LIVE_BUILD_DESC_DIAGNOSTIC %"
                                   PRId64 " %s\\n", cell64(row, 0), description);
            SPARSE_REQUIRE(written > 0 && (size_t)written < sizeof line);
            SPARSE_REQUIRE(write(STDERR_FILENO, line, (size_t)written) == written);""",
)
args.output.write_text(source)
