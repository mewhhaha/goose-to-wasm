#!/usr/bin/env python3
"""Emit ownership event shapes at each measured body boundary."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()
    old = '''    reverse_write_state(checkpoint_program, checkpoint_checker, role, event);
    fprintf(stderr, "LIVE_BATCH_CAPTURE'''
    new = r'''    reverse_write_state(checkpoint_program, checkpoint_checker, role, event);
    const OwnedTape *tape = &owned->side[WORKER];
    int32_t first = event - tape->events;
    for (int32_t i = first; i < tape->count; ++i) {
        const OwnedEvent *row = &tape->events[i];
        char line[1024];
        int n = snprintf(line, sizeof line, "LIVE_SCRATCH_EVENT %d %" PRId64 " %d %" PRId64
                         " %" PRId64 " %d %d %d", role, fn, i - first,
                         row->category, row->function, row->first < 0 ? -1 : row->first - first,
                         row->last < 0 ? -1 : row->last - first,
                         i == first || row->next < 0 ? -1 : row->next - first);
        for (size_t d = 0; d < O_COUNT; ++d) {
            assert(row->end[d] >= row->begin[d]);
            int added = snprintf(line + n, sizeof line - (size_t)n, " %" PRId64 " %" PRId64,
                                 row->begin[d] - event->begin[d], row->end[d] - event->begin[d]);
            assert(added > 0 && (size_t)(n + added + 1) < sizeof line);
            n += added;
        }
        line[n++] = '\n';
        ssize_t sent;
        do { sent = write(STDERR_FILENO, line, (size_t)n); } while (sent < 0 && errno == EINTR);
        assert(sent == n);
    }
    fprintf(stderr, "LIVE_BATCH_CAPTURE'''
    assert source.count(old) == 1
    args.output.write_text(source.replace(old, new))


if __name__ == '__main__':
    main()
