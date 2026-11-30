#!/usr/bin/env python3
"""Try shared-input forks after declaration and global setup."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('g_s15954=g_v665;\ng_t1 g_v666=g_s9648;',
        'g_s15954=g_v665;\nif (!g_s9648) split_launch(3, g_s9647);\ng_t1 g_v666=g_s9648;')
replace('g_s15884.f104=g_v880;\ng_init_322',
        'g_s15884.f104=g_v880;\nsplit_launch(4, g_s9647);\ng_init_322')
replace('    int selected = !strcmp(value, "parse") ? 1 : !strcmp(value, "check") ? 2 : 0;',
        '''    int selected = !strcmp(value, "parse") ? 1 : !strcmp(value, "check") ? 2 :
                   !strcmp(value, "decls") ? 3 : !strcmp(value, "globals") ? 4 : 0;''')
replace('    if (phase == 2) private_parsed_prepare(program);',
        '    if (phase >= 2) private_parsed_prepare(program);')
replace('static DemandSpan demand_span;', '''static DemandSpan demand_span;
static uint64_t prefix_began;
static struct rusage prefix_usage;

static void prefix_start(void) {
    if (!getenv("GOOSE_NATIVE_MEASURE_SPAN")) return;
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &prefix_usage) == 0);
    prefix_began = delta_ns();
}''')
replace('    if (node == demand_span.launch) {\n        SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &demand_span.baseline) == 0);',
        '''    if (node == demand_span.launch) {
        SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &demand_span.baseline) == 0);
        if (prefix_began) {
            fprintf(stderr, "NATIVE_CHECK_PREFIX %" PRIu64 " %ld %" PRId64 " %" PRId64 "\\n",
                    delta_ns() - prefix_began, demand_span.baseline.ru_minflt - prefix_usage.ru_minflt,
                    micros(demand_span.baseline.ru_utime) - micros(prefix_usage.ru_utime),
                    micros(demand_span.baseline.ru_stime) - micros(prefix_usage.ru_stime));
            prefix_began = 0;
        }''')
replace('static void split_launch(int phase, GRef program) {',
        'static void split_launch(int phase, GRef program) {\n    if (phase == 2) prefix_start();')

replace('static uint64_t prefix_began;', 'static uint64_t prefix_began, split_pool_stop_ns;')
replace('    g_cpool_shutdown();\n    if (phase >= 2) private_parsed_prepare(program);',
        '''    uint64_t stopping = delta_ns();
    g_cpool_shutdown();
    split_pool_stop_ns = delta_ns() - stopping;
    if (phase >= 2) private_parsed_prepare(program);''')
replace('static void split_report(void) {\n    private_parsed_report();',
        '''static void split_report(void) {
    fprintf(stderr, "NATIVE_SPLIT_SETUP %" PRIu64 "\\n", split_pool_stop_ns);
    private_parsed_report();''')
args.output.write_text(source)
