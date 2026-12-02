#!/usr/bin/env python3
"""Give lower and compile two independent workers from one inherited checkpoint."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = '    snapshot_tracking = !strcmp(lower_batch, "compile-track");'
insert(anchor, '''    snapshot_tracking = !strcmp(lower_batch, "compile-track") ||
                        !strcmp(lower_batch, "compile-track-lower");''')
anchor = '''    if (snapshot) {
        g_fn145270(cut->base, p, c, FOLLOWING_COMPILE);
    } else if (lower_batch && !strcmp(lower_batch, "siblings")) {'''
insert(anchor, '''    pid_t lower_peer = 0;
    if (snapshot && !strncmp(lower_batch, "compile-pair", strlen("compile-pair"))) {
        lower_peer = fork();
        if (lower_peer == 0) {
            g_fn145270(cut->base, p, c, LOWER);
            _exit(0);
        }
    }
    if (snapshot) {
        const int64_t target = !strcmp(lower_batch, "compile-track-lower") ? LOWER : FOLLOWING_COMPILE;
        g_fn145270(cut->base, p, c, target);
    } else if (lower_batch && !strcmp(lower_batch, "siblings")) {''')
anchor = "    snapshot_dump('W');"
insert(anchor, """    if (lower_peer > 0) {
        int status;
        pid_t waited;
        do { waited = waitpid(lower_peer, &status, 0); } while (waited < 0 && errno == EINTR);
        SPARSE_REQUIRE(waited == lower_peer && status == 0);
    }
""" + anchor)
args.output.write_text(source)
