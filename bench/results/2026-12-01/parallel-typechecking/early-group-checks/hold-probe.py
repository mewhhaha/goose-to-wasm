#!/usr/bin/env python3
"""Control for the early probe's lifetime while it still shares launch pages."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()
    position = '    if (early_prefix_plan) probe_early_prefix(base, p, c);'
    assert source.count(position) == 1
    source = source.replace(position, position + '''
    const char *hold = getenv("GOOSE_GROUP_EARLY_HOLD_US");
    if (hold) {
        char *end;
        long us = strtol(hold, &end, 10);
        SPARSE_REQUIRE(end != hold && !*end && us > 0 && us < 1000000 &&
                       !peer_exchange->group_function);
        struct timespec duration = {0, us * 1000};
        uint64_t started = delta_ns();
        int status;
        do {
            status = nanosleep(&duration, &duration);
        } while (status < 0 && errno == EINTR);
        SPARSE_REQUIRE(status == 0);
        fprintf(stderr, "LIVE_EARLY_GROUP_HOLD %" PRIu64 " %" PRIu64 "\\n", started, delta_ns());
    }''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
