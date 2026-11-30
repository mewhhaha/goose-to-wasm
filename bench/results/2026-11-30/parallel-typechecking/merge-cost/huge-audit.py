#!/usr/bin/env python3
"""Measure resident and huge pages for the same tables at the ordered join."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int64_t lookahead(int64_t base,', '''static void report_data_pages(const char *phase, GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_DATA_PAGES")) return;
    const int tables[] = {T_P_nodes, T_P_types, T_P_symbols, T_C_syntax_nodes,
                          T_C_effect_lists, T_C_return_root_lists};
    enum { total = sizeof tables / sizeof *tables };
    uint64_t rss[total] = {0}, huge[total] = {0};
    uintptr_t begin[total], end[total];
    for (size_t i = 0; i < total; ++i) {
        GArray a = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), tables[i]);
        begin[i] = (uintptr_t)a.data;
        end[i] = begin[i] + (size_t)a.len * (size_t)a.region->width;
    }
    FILE *f = fopen("/proc/self/smaps", "r");
    SPARSE_REQUIRE(f);
    char line[256];
    uintptr_t lo = 0, hi = 0;
    while (fgets(line, sizeof line, f)) {
        uint64_t bytes;
        uintptr_t next_lo, next_hi;
        if (sscanf(line, "%" SCNxPTR "-%" SCNxPTR, &next_lo, &next_hi) == 2) {
            lo = next_lo;
            hi = next_hi;
            continue;
        }
        uint64_t *field;
        if (sscanf(line, "Rss: %" SCNu64 " kB", &bytes) == 1) field = rss;
        else if (sscanf(line, "AnonHugePages: %" SCNu64 " kB", &bytes) == 1) field = huge;
        else continue;
        for (size_t i = 0; i < total; ++i)
            if (lo < end[i] && hi > begin[i]) field[i] += bytes;
    }
    SPARSE_REQUIRE(fclose(f) == 0);
    for (size_t i = 0; i < total; ++i)
        fprintf(stderr, "LIVE_DATA_PAGES %s %d %" PRIuPTR " %" PRIu64 " %" PRIu64 "\\n",
                phase, tables[i], end[i] - begin[i], rss[i], huge[i]);
}

static int64_t lookahead(int64_t base,''')
replace('''        checkpoint_span_read(&checkpoint_demand);
        check(base, p, c, target);
        checkpoint_span_report();''', '''        checkpoint_span_read(&checkpoint_demand);
        report_data_pages("serial-before", p, c);
        check(base, p, c, target);
        report_data_pages("serial-after", p, c);
        checkpoint_span_report();''')
replace('''        if (prelude_only) coordinator_finish_pages();
        profile_state_parts''', '''        if (prelude_only) coordinator_finish_pages();
        report_data_pages("parallel-before", p, c);
        profile_state_parts''')
replace('''            fprintf(stderr, "LIVE_STATE_INSTALLED\\n");
        }
        owner_stop();''', '''            fprintf(stderr, "LIVE_STATE_INSTALLED\\n");
            report_data_pages("parallel-after", p, c);
        }
        owner_stop();''')
args.output.write_text(s)
