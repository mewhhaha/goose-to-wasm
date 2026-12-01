#!/usr/bin/env python3
"""Add the private native checker checkout to the standalone Blot2 probe."""
import argparse
from pathlib import Path
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


reference_types = set(re.findall(r'^typedef GRef (g_t\d+);$', source, re.M))
fields = []
for number, (native, alias) in enumerate((('g_t29', 'DeltaProgram'), ('g_t180', 'DeltaChecker'))):
    body, = re.findall(rf'^typedef struct \{{([^{{}}]*)\}} {native};$', source, re.M)
    refs = [field for type_name, field in re.findall(r'(g_t\d+) (f\d+);', body)
            if type_name in reference_types]
    if not refs:
        raise ValueError(f'no reference fields in {alias}')
    arg = ('p', 'c')[number]
    fields.extend(f'{{({arg}), offsetof({alias}, {field})}}' for field in refs)
print(f'Checkout rebinds {len(fields)} Program and Checker array fields')
layout = '#define CHECKOUT_FIELDS(out, p, c) CheckoutField out[] = { \\\n    '
layout += ', \\\n    '.join(fields) + ' \\\n}\n'
checkout_source = Path(__file__).with_name('checkout.c').read_text()

replace('static int delta_pagemap = -1, delta_clear = -1, delta_child, delta_ready, delta_trace;',
        'static int delta_pagemap = -1, delta_clear = -1, delta_ready, delta_trace;\n'
        'static GS_TLS int delta_child;')
replace('static int owned_fd[2], owned_side = -1;',
        'static int owned_fd[2];\nstatic GS_TLS int owned_side = -1;')
replace('static const uint8_t *owner_cursors[O_COUNT];',
        'static GS_TLS const uint8_t *owner_cursors[O_COUNT];')
a = source.index('    if (owner_direct) {', source.index('static void native_owner_open('))
b = source.index('\n}', a)
cursors = source[a:b].strip('\n')
replace(cursors, '    set_owner_cursors(p, c);')
replace('static void native_owner_open(GRef p, GRef c) {',
        'static void set_owner_cursors(GRef p, GRef c) {\n' + cursors + '\n}\n\n'
        'static void native_owner_open(GRef p, GRef c) {')
replace('static SparseBefore sparse_before[DELTA_TABLES];',
        '''static SparseBefore sparse_process_before[DELTA_TABLES];
static GS_TLS SparseBefore (*sparse_thread_before)[DELTA_TABLES];
#define sparse_before (*(sparse_thread_before ? sparse_thread_before : &sparse_process_before))
static void checkout_reject(int code);''')
replace('    if (size > packet_writer->limit - at) _exit(97);',
        '    if (size > packet_writer->limit - at) checkout_reject(97);')
replace('''        _exit(83);
    }
    if (policy == SPARSE_ROWS)''',
        '''        checkout_reject(83);
    }
    if (policy == SPARSE_ROWS)''')
replace('    if (write(native_signals[1], &ready, 1)!=1) _exit(82);',
        '    if (write(native_signals[1], &ready, 1)!=1) checkout_reject(82);')

replace('static int64_t reject_checker_worker(bool packet_read) {',
        layout + checkout_source + '\nstatic bool checkout_mode;\n\n'
        'static int64_t reject_checker_worker(bool packet_read) {')
replace('''    do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
    assert(worker == look_state.pid);
    fprintf(stderr, "NATIVE_WORKER_REJECTED''',
        '''    if (checkout_mode) {
        status = checkout_join() << 8;
    } else {
        do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
        SPARSE_REQUIRE(worker == look_state.pid);
    }
    fprintf(stderr, "NATIVE_WORKER_REJECTED''')
replace('''        g_cpool_shutdown();
        prefix_part("pool_shutdown");''',
        '''        g_cpool_shutdown();
        prefix_part("pool_shutdown");
        if (compile_predecessor && getenv("GOOSE_COMPILE_PRIVATE_CHECKER")) {
            SPARSE_REQUIRE(owned && native_shared && !append_table_count && !peer_exchange &&
                           !getenv("GOOSE_NATIVE_PACK_SPLIT") &&
                           !getenv("GOOSE_NATIVE_COMPLETE_PACK_SHARDS") &&
                           !getenv("GOOSE_NATIVE_BODY_INDEX_ENCODE") &&
                           !getenv("GOOSE_NATIVE_EARLY_OWNERSHIP"));
            checkout_mode = checkout_start(base, p, c, look_state.callee, check);
            if (checkout_mode) {
                owned_side = PREDECESSOR;
                look_check(base, p, c, target, check, &look_state.predecessor);
                return -1;
            }
        }''')
replace('''    if (node == look_state.demand && look_state.pid > 0) {
        reap_root_probe();''',
        '''    if (node == look_state.demand && (look_state.pid > 0 || checkout_mode)) {
        reap_root_probe();''')
replace('''        if (native_shared) native_shared->demand = delta_ns();
        if (stream_packet) stream_snapshot(p, c, PREDECESSOR);''',
        '''        if (native_shared) native_shared->demand = delta_ns();
        if (checkout_mode) {
            int rejected = checkout_join();
            if (rejected) {
                SPARSE_REQUIRE(close(owned_fd[0]) == 0);
                fprintf(stderr, "LIVE_CHECKOUT_REJECTED %d\\n", rejected);
                return reject_checker_worker(false);
            }
        }
        if (stream_packet) stream_snapshot(p, c, PREDECESSOR);''')
replace('''        } else {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
            if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        }''',
        '''        } else if (!checkout_mode) {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
            if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        }
        checkout_mode = false;''')
args.output.write_text(source)
