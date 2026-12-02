#!/usr/bin/env python3
"""Fork both ordered checker workers from the effectHeaders entry state."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace('static bool staggered_training(void) {', '''static bool shared_launch(void) {
    return staggered() && strstr(lower_batch, "-shared");
}

static bool staggered_training(void) {''')
replace('return lower_batch && !strcmp(lower_batch, "compile-stagger-track");',
        'return staggered() && strstr(lower_batch, "-track");')
replace('''    lower_child = true;
    first_delta_child = true;
    if (snapshot) {''', '''    lower_child = true;
    first_delta_child = true;
    pid_t lower_peer = 0;
    if (shared_launch()) {
        const uint64_t split = delta_ns();
        lower_peer = fork();
        if (lower_peer == 0) staggered_lower = true;
        else {
            // Inline fallback stays available if the second worker could not start.
            fprintf(stderr, "LOWER_SHARED_FORK %" PRIu64 " %" PRIu64 " %d\\n",
                    split, delta_ns(), lower_peer > 0);
        }
    }
    if (snapshot) {''')
replace('''    uint64_t worker_start = delta_ns();
    pid_t lower_peer = 0;''', '''    uint64_t worker_start = delta_ns();''')
replace('''    snapshot_dump('W');
    fprintf(stderr, "LOWER_WORK''', '''    snapshot_dump(shared_launch() && staggered_lower ? 'L' : 'W');
    fprintf(stderr, "LOWER_WORK''')
replace("if (access && (side == 'W' || (access & 2)))",
        "if (access && (side != 'P' || (access & 2)))")
replace('if (staggered() && lower_attempted && !staggered_training()) {',
        'if (staggered() && lower_attempted && !shared_launch() && !staggered_training()) {')
args.output.write_text(source)
