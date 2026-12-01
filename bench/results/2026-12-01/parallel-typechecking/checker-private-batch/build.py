#!/usr/bin/env python3
"""Give existing late-batch transfers an isolated native thread image."""
from pathlib import Path
import re
import sys


source, old_checkout, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


reference_types = set(re.findall(r'^typedef GRef (g_t\d+);$', text, re.M))
fields = []
for argument, native, alias in [('p', 'g_t29', 'DeltaProgram'), ('c', 'g_t180', 'DeltaChecker')]:
    body, = re.findall(rf'^typedef struct \{{([^{{}}]*)\}} {native};$', text, re.M)
    fields.extend(f'{{({argument}), offsetof({alias}, {field})}}'
                  for type_name, field in re.findall(r'(g_t\d+) (f\d+);', body)
                  if type_name in reference_types)
assert len(fields) == 95, len(fields)
layout = '#define CHECKOUT_FIELDS(out, p, c) CheckoutField out[] = { \\\n    '
layout += ', \\\n    '.join(fields) + ' \\\n}\n'
previous = old_checkout.read_text()
a = previous.index('static bool checkout_headers(')
b = previous.index('\nstatic bool checkout_snapshot', a)
header_copy = previous[a:b].replace('native_page', 'late_page')
private_image = Path(__file__).with_name('late-image.c').read_text()
private_image = private_image.replace('CHECKOUT_HEADERS_IMPLEMENTATION', header_copy)

replace('static int delta_pagemap = -1, delta_clear = -1, delta_child, delta_ready, delta_trace;',
        'static int delta_pagemap = -1, delta_clear = -1, delta_ready, delta_trace;\n'
        'static GS_TLS int delta_child;')
for declaration in ('static int engine_side, engine_depth;',
                    'static bool check_batch_recorded[CHECK_BATCH_LIMIT];',
                    'static EffectCall *effect_call;',
                    'static int effect_trace = -1;',
                    'static int64_t effect_focus = -1;'):
    replace(declaration, declaration.replace('static ', 'static GS_TLS ', 1))
replace('static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {\n    (void)ctx;\n    uint8_t *hit = (uint8_t *)info->si_addr;',
        'static int late_fault(uintptr_t address);\n'
        'static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {\n    (void)ctx;\n'
        '    uint8_t *hit = (uint8_t *)info->si_addr;\n    if (late_fault((uintptr_t)hit)) return;')
replace('static void engine_lane_reap(void) {',
        'static void late_finish(void);\nstatic void engine_lane_reap(void) {\n    late_finish();')
replace('static _Noreturn void transfer_worker_finish(GRef p, GRef c);',
        'static GS_TLS sigjmp_buf *late_return;\n'
        'static _Noreturn void transfer_worker_finish(GRef p, GRef c);')
private_image = private_image.replace('static GS_TLS sigjmp_buf *late_return;\n', '')
replace('    engine_build_keys(p, c, tape);\n    _exit(0);',
        '    engine_build_keys(p, c, tape);\n    if (late_return) siglongjmp(*late_return, 1);\n    _exit(0);')
anchor = 'static void engine_launch(int64_t base, GRef p, GRef c) {'
replace(anchor, layout + private_image + '\n' + anchor)
replace('''    if (!engine_no_fork) {
        g_cpool_shutdown();''', '''    if (!engine_no_fork && getenv("GOOSE_ENGINE_THREAD")) {
        SPARSE_REQUIRE(check_batch_count && !engine_trace && !engine_split &&
                       !engine_idle_fork && engine_node_mode == NODE_BASE);
        if (!late_start(base, p, c)) {
            fputs("LIVE_ENGINE_LANE_THREAD_SHAPE_REJECT\\n", stderr);
            engine_no_fork = true;
        }
    } else if (!engine_no_fork) {
        g_cpool_shutdown();''')
a = text.index('static void engine_lane_check_worker(int64_t base, GRef p, GRef c) {')
b = text.index('static bool engine_first_annotation;', a)
text = text[:a] + text[a:b].replace('RUSAGE_SELF', 'RUSAGE_THREAD') + text[b:]
replace('''    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    fprintf(stderr, "LIVE_ENGINE_LANE_MARK''', '''    SPARSE_REQUIRE(getrusage(RUSAGE_THREAD, &usage) == 0);
    fprintf(stderr, "LIVE_ENGINE_LANE_MARK''')
target.write_text(text)
