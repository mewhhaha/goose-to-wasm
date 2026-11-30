#!/usr/bin/env python3
"""Use Linux soft-dirty bits and a frozen worker child for the page packet."""
from pathlib import Path
import argparse

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


marker = "    size_t node_tags, syntax_tags;"
replace(marker, marker + "\n    uint64_t snapshot_ns;\n    size_t snapshot_batches, snapshot_polled;")
marker = "static void native_start(GRef p_ref, GRef c_ref) {"
replace(marker, (here / "soft-dirty.c").read_text() + "\n" + marker)
marker = '    if (!getenv("GOOSE_NATIVE_PUBLICATION")) return;'
replace(marker, marker + '\n    kernel_dirty_pages = getenv("GOOSE_NATIVE_SOFT_DIRTY") != NULL;')
marker = '''    const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
    SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &sparse_previous) == 0);'''
replace(marker, '''    if (!kernel_dirty_pages) {
        const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
        SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &sparse_previous) == 0);
    }''')
marker = '''        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, PROT_READ) == 0);
    }
}'''
replace(marker, '''        SPARSE_REQUIRE(t->pages != NULL);
        if (!kernel_dirty_pages)
            SPARSE_REQUIRE(mprotect((void *)t->first, t->limit - t->first, PROT_READ) == 0);
    }
    if (kernel_dirty_pages) hold_original_pages();
}''')
marker = "    native_shared->work_end = delta_ns();"
replace(marker, marker + "\n    if (kernel_dirty_pages) save_kernel_dirty_pages();")
marker = "static void report_packet(void) {"
replace(marker, marker + '''
    if (kernel_dirty_pages)
        fprintf(stderr, "NATIVE_SNAPSHOT %" PRIu64 " %zu %zu\\n", native_shared->snapshot_ns,
                native_shared->snapshot_batches, native_shared->snapshot_polled);''')
marker = """static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                         LeaseCheck check) {"""
replace(marker, (here / "span.c").read_text() + "\n" + marker + """
    mark_demand_span(node);""")
args.output.write_text(source)
