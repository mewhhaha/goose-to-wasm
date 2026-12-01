#!/usr/bin/env python3
"""Reuse relocation bounds across indexes and fill their defaults in bulk."""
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


replace("static bool publish_index_tails;", "static bool publish_index_tails, publish_index_bounds;")
replace("""    publish_body_rows = install_mode &&""",
        """    publish_index_bounds = publish_index_tails && getenv("GOOSE_NATIVE_BODY_INDEX_BOUNDS");
    publish_body_rows = install_mode &&""")
needle = "static PlainPlan state_prepare_plain(int table, int domain) {"
replace(needle, Path(__file__).with_name("bounds.c").read_text() + "\n\n" + needle)
replace("""        if (size < start) size = start < d->worker_len ? start : d->worker_len;
        for (int64_t i = start; i < d->worker_len; i++) {
            int64_t slot = indexed_slot(table, by, i);
            if (slot >= size) size = slot + 1;
        }""",
        """        if (publish_index_bounds) {
            IndexBounds *bounds = by == O_NODES ? &node_bounds : &symbol_bounds;
            int64_t end = index_tail_bound(&native_maps[by], bias, d->worker_len, bounds);
            if (end > size) size = end;
        } else {
            if (size < start) size = start < d->worker_len ? start : d->worker_len;
            for (int64_t i = start; i < d->worker_len; i++) {
                int64_t slot = indexed_slot(table, by, i);
                if (slot >= size) size = slot + 1;
            }
        }""")
replace("""        } else {
            for (int64_t i = prior; i < size; i++) memcpy(out.data + (size_t)i * width, empty, width);
        }
    }
    const uint8_t *log""",
        """        } else if (!publish_index_bounds || !fill_index_tail(plan, empty)) {
            for (int64_t i = prior; i < size; i++) memcpy(out.data + (size_t)i * width, empty, width);
        }
    }
    const uint8_t *log""")
replace("""    if (fast_state) fprintf(stderr, "LIVE_STATE_FAST""",
        """    if (publish_index_bounds) {
        fprintf(stderr, "LIVE_BODY_INDEX_BOUNDS %zu %zu\\n", node_bounds.count, symbol_bounds.count);
        clear_index_bounds();
    }
    if (fast_state) fprintf(stderr, "LIVE_STATE_FAST""")
args.output.write_text(source)
