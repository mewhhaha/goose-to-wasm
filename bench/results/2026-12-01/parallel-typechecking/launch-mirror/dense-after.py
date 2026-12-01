#!/usr/bin/env python3
"""Restore dense coordinator pages while it installs the final packet."""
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


replace("""        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);
        bool shadow""",
        """        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);
        const bool restore_pair = independent_complete && !prelude_only &&
                                  stream_stage == 1 && install_mode == 2 && native_shared;
        if (restore_pair) begin_huge_restore(p, c);
        bool shadow""")
replace("""            if (prelude_only && stream_stage == 1 && !early_frontend && !worker_pages_enabled) restore_dense_pages(p, c);""",
        """            if (restore_pair || (prelude_only && stream_stage == 1 &&
                                 !early_frontend && !worker_pages_enabled))
                restore_dense_pages(p, c);""")
args.output.write_text(source)
