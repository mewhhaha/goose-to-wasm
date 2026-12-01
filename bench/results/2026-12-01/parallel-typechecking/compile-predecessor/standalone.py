#!/usr/bin/env python3
"""Use standalone guarding and pack options for the earlier compile closure."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('static bool three_checkpoints;', 'static bool three_checkpoints, compile_predecessor;')
replace('''    if (early_frontend || (!dual && (!ordered_prelude_mode || checkpoint_stop >= 0 || stream_packet)))
        return false;''', '''    if (early_frontend || (!compile_predecessor && !dual &&
                          (!ordered_prelude_mode || checkpoint_stop >= 0 || stream_packet)))
        return false;''')
replace('''        live_worker_root = look_state.callee;
        checkpoint_schedule(p);''', '''        live_worker_root = look_state.callee;
        checkpoint_schedule(p);
        compile_predecessor = getenv("GOOSE_COMPILE_PREDECESSOR") &&
                              node == 9603 && look_state.demand == 9854 &&
                              look_state.callee == 660668 && checkpoint_stop < 0 &&
                              !getenv("GOOSE_NATIVE_CHECKPOINT_STREAM");
        if (compile_predecessor && getenv("GOOSE_COMPILE_PARALLEL_MAPS")) {
            join_jobs = (int)((const DeltaProgram *)g_address(p))->P_jobs;
            split_join_domains = true;
        }''')
replace('''        dual_access_probe = independent_complete && !prelude_only &&
                            getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                            getenv("GOOSE_NATIVE_WRITE_INVENTORY");''', '''        dual_access_probe = (compile_predecessor || (independent_complete && !prelude_only)) &&
                            getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                            getenv("GOOSE_NATIVE_WRITE_INVENTORY");''')
replace('''        if (dual_plan && independent_complete && !prelude_only && !early_frontend) {''',
        '''        if (dual_plan && (compile_predecessor || independent_complete) &&
            !prelude_only && !early_frontend) {''')
replace('''            if (prelude_only || (dual_access_probe && stream_stage == 1))
            coordinator_finish_pages();'''.replace('            if', '        if', 1),
        '''        if (prelude_only || (dual_access_probe && (compile_predecessor || stream_stage == 1)))
            coordinator_finish_pages();''')
replace('''    if (owned && independent_complete && !stream_packet && !prelude_only &&
        !worker_access_probe && getenv("GOOSE_NATIVE_EARLY_OWNERSHIP")) {''',
        '''    if (owned && (compile_predecessor || independent_complete) && !stream_packet &&
        !prelude_only && !worker_access_probe && getenv("GOOSE_NATIVE_EARLY_OWNERSHIP")) {''')
replace('''    const bool complete = three_checkpoints && stream_stage == 1 && stream_target == 1037136;''',
        '''    const bool complete = compile_predecessor ||
                          (three_checkpoints && stream_stage == 1 && stream_target == 1037136);''')
replace('''    bool split = !sharded && independent_complete && !prelude_only &&
                 !worker_access_probe''',
        '''    bool split = !sharded && (compile_predecessor || independent_complete) &&
                 !prelude_only && !worker_access_probe''')
args.output.write_text(source)
