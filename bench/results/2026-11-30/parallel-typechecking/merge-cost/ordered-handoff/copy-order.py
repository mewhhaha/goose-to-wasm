#!/usr/bin/env python3
"""Test whether copying in the worker before coordinator writes preserves huge pages."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('''    if (!independent_complete) return;
    if (early_frontend) {''', '''    if (!independent_complete) return;
    int copied[2] = {-1, -1};
    if (worker_pages_enabled && getenv("GOOSE_NATIVE_WORKER_COPY") &&
        getenv("GOOSE_NATIVE_WORKER_COPY_ORDER"))
        SPARSE_REQUIRE(pipe2(copied, O_CLOEXEC) == 0);
    if (early_frontend) {''')
replace('''        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) return;''', '''        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) {
            if (copied[0] >= 0) {
                close(copied[1]);
                char ready;
                ssize_t received;
                uint64_t start = delta_ns();
                do { received = read(copied[0], &ready, 1); } while (received < 0 && errno == EINTR);
                close(copied[0]);
                fprintf(stderr, "LIVE_WORKER_COPY_ORDER %zd %" PRIu64 "\\n", received, delta_ns() - start);
            }
            return;
        }
        if (copied[0] >= 0) close(copied[0]);''')
replace('''    if (worker_pages_enabled) prepare_worker_pages(p, c);
    native_track();''', '''    if (worker_pages_enabled) prepare_worker_pages(p, c);
    if (copied[1] >= 0) {
        char ready = 1;
        ssize_t sent;
        do { sent = write(copied[1], &ready, 1); } while (sent < 0 && errno == EINTR);
        SPARSE_REQUIRE(sent == 1);
        close(copied[1]);
    }
    native_track();''')
args.output.write_text(source)
