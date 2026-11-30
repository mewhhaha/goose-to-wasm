#!/usr/bin/env python3
"""Collect real ready-at-entry measurements without a whole-worker join."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


mark = 'static int native_owner_frame_fast(int64_t tag, int64_t fn) {'
native = Path(__file__).with_name('stream.c').read_text()
replace(mark, native + '\n' + mark + '\n    if (stream_frame(tag, fn)) return true;')
replace('uint8_t gt_owner_active(void) { return owned_side >= 0 || owner_tracking != 0; }',
        'uint8_t gt_owner_active(void) { return stream || owned_side >= 0 || owner_tracking != 0; }')
mark = '    char row[240];\n    int n = snprintf(row, sizeof row, "SITE %c'
replace(mark, '    if (stream) return;\n' + mark)
mark = '        native_owner_open(p, c);'
replace(mark, '        stream_open(p, c);\n' + mark)
mark = '            native_finish(p, c);'
replace(mark, '            stream_keys(p, c, STREAM_WORKER);\n' + mark)
mark = '        if (native_shared) native_shared->demand = delta_ns();'
race = '''        if (stream) {
            stream->demand = delta_ns();
            stream_site(node, target);

            stream_role = STREAM_ORDERED;
            look_check(base, p, c, target, check, &look_state.serial);
            stream_keys(p, c, STREAM_ORDERED);
            if (!stream_serial) {
                int status;
                pid_t got;
                do {
                    got = waitpid(look_state.pid, &status, 0);
                } while (got < 0 && errno == EINTR);
                if (got != look_state.pid || !WIFEXITED(status) || WEXITSTATUS(status)) abort();
            }
            stream_report();
            peer_complete();
            look_print("PREDECESSOR", &look_state.predecessor);
            look_print("EARLY", look_state.result);
            look_print("SERIAL", &look_state.serial);
            munmap(look_state.result, sizeof(LookWork));
            look_state.pid = 0;
            look_state.enabled = 0;
            return -1;
        }
'''
replace(mark, race + mark)
replace('    if (node == look_state.demand && look_state.pid > 0) {',
        '    if (node == look_state.demand && (look_state.pid > 0 || stream)) {')
mark = '        g_cpool_shutdown();\n        look_state.pid = fork();'
replace(mark, '''        if (stream && stream_serial) {
            stream_role = STREAM_PREDECESSOR;
            stream_site(node, target);
            look_check(base, p, c, target, check, &look_state.predecessor);
            return -1;
        }
''' + mark)
mark = '    int64_t ahead = lookahead(base, p, c, node, target, check);'
replace(mark, '    stream_site(node, target);\n' + mark)
mark = '        native_owner_stage(PREDECESSOR);'

replace(mark, mark + '''
        if (stream) {
            stream_role = STREAM_PREDECESSOR;
            stream_site(node, target);
        }''')
mark = '            native_owner_stage(WORKER);'
replace(mark, mark + '\n            if (stream) stream_role = STREAM_WORKER;')
args.output.write_text(source)
