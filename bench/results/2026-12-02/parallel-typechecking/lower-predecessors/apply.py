#!/usr/bin/env python3
"""Stage the ordered preflight and apply sealed plan ranges in bounded lanes."""
import argparse
from pathlib import Path


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
p.add_argument("out", type=Path)
args = p.parse_args()
source = args.source.read_text()
anchor = "static bool transfer_try_install(GRef p, GRef c, int64_t fn) {"
assert source.count(anchor) == 1
source = source.replace(anchor, Path(__file__).with_name("publish.c").read_text() + "\n" + anchor)
start = source.index(anchor)
end = source.index("\nstatic LowerTransfer *lower_transfer_for", start)
install = source[start:end]

checks = """    if (!transfer_scalars(p, c, &active_transfer->plan->ordered, false)) {
        transfer_log("pre-scalar", fn, 0);
        return false;
    }
    if (!transfer_validate(p, c, active_transfer->outputs, active_transfer->plan->output_count, false)) return false;
"""
assert install.count(checks) == 1
install = install.replace(checks, "    if (!early_preflight && !transfer_preflight(p, c, fn)) return false;\n")
wait = "    uint64_t available = __atomic_load_n(&active_transfer->receipt->published, __ATOMIC_ACQUIRE);"
assert install.count(wait) == 1
install = install.replace(wait, """    const bool early_preflight = getenv("GOOSE_LOWER_EARLY_PREFLIGHT") != NULL;
    if (early_preflight && !transfer_preflight(p, c, fn)) return false;
""" + wait)
start_copy = install.index("    int64_t table = -1;")
end_copy = install.index("    transfer_commit_scalar(", start_copy)
original = install[start_copy:end_copy]
patch = "        const uint8_t *patch = transfer_bytes(block->after_offset, bytes);"
assert original.count(patch) == 1
original = original.replace(patch, """        if (block->source == -2) {
            transfer_fill(block, dest);
            continue;
        }
""" + patch)
install = install[:start_copy] + """    if (!getenv("GOOSE_LOWER_PARALLEL_APPLY") || !transfer_parallel_apply(p, c)) {
""" + "".join("    " + line for line in original.splitlines(keepends=True)) + "    }\n" + install[end_copy:]
args.out.write_text(source[:start] + install + source[end:])
