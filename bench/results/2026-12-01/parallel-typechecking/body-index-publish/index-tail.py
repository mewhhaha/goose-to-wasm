#!/usr/bin/env python3
"""Publish indexed body allocations as keyed non-default appends."""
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


base = Path(__file__).parent
replace("    size_t patch_at, patch_pages;\n} SparseDiff;",
        "    size_t patch_at, patch_pages, index_rows;\n    bool indexed_tail;\n} SparseDiff;")
needle = "static size_t sparse_copy(const void *data, size_t size);"
replace(needle, needle + "\n\n" + (base / "pack.c").read_text())
replace("""        if (coordinator_rebuilds(table)) continue;
        const SparseBefore *before""",
        """        if (coordinator_rebuilds(table) || worker_index_tail(table)) continue;
        const SparseBefore *before""")
replace("""    publish_body_rows = install_mode &&""",
        """    publish_index_tails = install_mode && getenv("GOOSE_NATIVE_BODY_INDEX_TAILS") &&
                          getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") &&
                          !getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                          !getenv("GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY");
    publish_body_rows = install_mode &&""")
replace("""            if (!shared_append_publish(i, extra, bytes, diff)) sparse_copy(extra, bytes);""",
        """            if (worker_index_tail(i))
                pack_index_tail(i, extra, before->array.len, array.len, diff);
            else if (!shared_append_publish(i, extra, bytes, diff)) sparse_copy(extra, bytes);""")
replace("""    SPARSE_REQUIRE(packet->worker_len >= first && packet->appended <= native_shared->bytes);""",
        """    SPARSE_REQUIRE(!packet->indexed_tail && packet->worker_len >= first &&
                   packet->appended <= native_shared->bytes);""")
needle = "static void state_apply_plain(const PlainPlan *plan) {"
replace(needle, (base / "install.c").read_text() + "\n\n" + needle)
replace("""    SPARSE_REQUIRE(log == end);
    log = live_appends(table).data;""",
        """    SPARSE_REQUIRE(log == end);
    if (d->indexed_tail) {
        install_index_tail(plan, d);
        return;
    }
    log = live_appends(table).data;""")
args.output.write_text(source)
