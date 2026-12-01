#!/usr/bin/env python3
"""Wire the live keyed sibling exchange into the experimental native checker."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f'expected one occurrence of {old!r}, found {source.count(old)}')
        source = source.replace(old, new, 1)

    prototypes = '''static int64_t sibling_shape_limit(int64_t, bool);
static int64_t sibling_route(int64_t, int64_t, GRef, GRef);
static g_t1 sibling_install_result(int64_t, GRef, GRef, int64_t, int64_t);
static void sibling_publish_result(int64_t, GRef, GRef, int64_t, int64_t, int64_t, int64_t);
'''
    point = 'G_L143868 g_t1 g_fn143868(int64_t g_base,g_t354 g_s9510,g_t1515 g_s9511,g_t5 g_s9512) {'
    update(point, prototypes + point)
    update('g_v5=g_fn143802(g_base+0);\ng_t1 g_v6=(g_t1)(g_v4<g_v5);',
           'g_v5=sibling_shape_limit(g_s9512,false);\ng_t1 g_v6=(g_t1)(g_v4<g_v5);')
    update('g_v19=g_fn143799(g_base+0);\ng_t1 g_v20=(g_t1)(g_v18<g_v19);',
           'g_v19=sibling_shape_limit(g_s9512,true);\ng_t1 g_v20=(g_t1)(g_v18<g_v19);')
    update('g_v180=g_fn143792(g_base+0,g_v178,g_v179);',
           'g_v180=sibling_route(g_v178,g_v179,g_s9538,g_s9539);')
    update('g_v193=g_fn144292(g_base+0,g_v188,g_v189,g_v190,g_v192);',
           'g_v193=sibling_install_result(g_base+0,g_v188,g_v189,g_v190,g_v192);')

    import re
    # The Goose defer is emitted at each return path. They all pass the
    # originally observed diagnostic counts and the same route.
    source, found = re.subn(r'^g_fn144222\((g_base\+\d+,g_v\d+,g_v\d+,g_v\d+,g_v\d+,g_v\d+,g_v\d+)\);$',
                             r'sibling_publish_result(\1);', source, flags=re.M)
    assert found, 'no producer defers found'

    update('static bool sibling_peer, sibling_peer_consumer, sibling_peer_excluded;',
           '''static bool sibling_peer, sibling_peer_consumer, sibling_peer_excluded;
static bool sibling_body_install;
static void sibling_body_create(void);
static void sibling_body_report(void);
static PeerSlot *sibling_body_slot(int64_t);
static bool sibling_project_packet(int64_t, int64_t *, int64_t);
static int64_t sibling_type_limit(void);''')
    update('''    }
}

static PeerSlot *peer_slot(int64_t route) {''', '''    }
    sibling_body_create();
}

static PeerSlot *peer_slot(int64_t route) {
    if (route > PEER_SLOTS) return sibling_body_slot(route);''')
    update('int64_t gt_peer_type_limit(void) { return peer_exchange->type_limit; }',
           '''int64_t gt_peer_type_limit(void) {
    int64_t limit = sibling_type_limit();
    return limit ? limit : peer_exchange->type_limit;
}''')
    update('''    if (len) memcpy(output.data, slot->result.words, (size_t)len * sizeof(int64_t));
    return len;''',
           '''    if (len) memcpy(output.data, slot->result.words, (size_t)len * sizeof(int64_t));
    if (route > PEER_SLOTS) {
        bool valid = sibling_project_packet(route, output.data, len);
        fprintf(stderr, "LIVE_KEYED_SIBLING_PROJECT %" PRId64 " %" PRId64 " %d %" PRId64 "\\n",
                slot->producer, slot->worker, valid, len);
        if (!valid || !sibling_body_install) return 0;
    }
    return len;''')
    update('''    munmap(peer, sizeof *peer);
    peer_exchange = NULL;''',
           '''    sibling_body_report();
    munmap(peer, sizeof *peer);
    peer_exchange = NULL;''')
    fault = 'static void sparse_fault(int signal_number, siginfo_t *info, void *context) {'
    update(fault, r'''static void report_sparse_hole(size_t table, size_t page) {
    char message[64] = "LIVE_KEYED_HOLE ";
    size_t at = sizeof "LIVE_KEYED_HOLE " - 1;
    const size_t fields[] = {table, page};
    for (size_t field = 0; field < sizeof fields / sizeof *fields; ++field) {
        char digits[24];
        size_t used = 0, number = fields[field];
        do {
            digits[used++] = '0' + (char)(number % 10);
            number /= 10;
        } while (number);
        while (used) message[at++] = digits[--used];
        message[at++] = field == 0 ? ' ' : '\n';
    }
    (void)write(STDERR_FILENO, message, at);
}

''' + fault)
    update('''        if (replica->hidden && index < replica->pages && !replica->keep[index])
            _exit(96);''',
           '''        if (replica->hidden && index < replica->pages && !replica->keep[index]) {
            report_sparse_hole(i, index);
            _exit(96);
        }''')
    update('''            if (replica->hidden && j < replica->pages && !replica->keep[j]) _exit(96);''',
           '''            if (replica->hidden && j < replica->pages && !replica->keep[j]) {
                report_sparse_hole(i, j);
                _exit(96);
            }''')
    body = Path(__file__).with_suffix('.c').read_text()
    update('static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {',
           body + '\nstatic void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
