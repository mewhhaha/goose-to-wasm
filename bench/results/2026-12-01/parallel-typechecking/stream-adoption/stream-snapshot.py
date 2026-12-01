"""Reuse guarded launch windows for a single checker streaming two results."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique compiler anchor: {old}')
    code = code.replace(old, new)


replace('static bool worker_pages_enabled, dual_snapshot, dual_access_probe;',
        'static bool worker_pages_enabled, dual_snapshot, dual_access_probe, stream_snapshot_probe;')
replace('''        dual_access_probe = independent_complete && !prelude_only &&
                            getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                            getenv("GOOSE_NATIVE_WRITE_INVENTORY");''', '''        const char *stream_plan = getenv("GOOSE_EARLY_STREAM_PLAN");
        stream_snapshot_probe = getenv("GOOSE_EARLY_STREAM_INVENTORY") != NULL;
        if (stream_plan || stream_snapshot_probe)
            SPARSE_REQUIRE(node == 9721 && payload_root && stream_packet && !independent_complete &&
                           !prelude_only && !ordered_prelude_mode);
        dual_access_probe = stream_snapshot_probe ||
                            (independent_complete && !prelude_only &&
                             getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                             getenv("GOOSE_NATIVE_WRITE_INVENTORY"));''')
replace('''        if (dual_plan && independent_complete && !prelude_only && !early_frontend) {''', '''        if (stream_plan) {
            dual_snapshot = true;
            SPARSE_REQUIRE(!dual_plan && !stream_snapshot_probe);
            dual_snapshot = stage_inherited_holes(stream_plan, program->P_jobs);
            if (!dual_snapshot) fputs("LIVE_STREAM_SNAPSHOT_UNAVAILABLE\\n", stderr);
        }
        if (dual_plan && independent_complete && !prelude_only && !early_frontend) {''')
replace('''        if (prelude_only || (dual_access_probe && stream_stage == 1))
            coordinator_finish_pages();''', '''        if (stream_snapshot_probe || prelude_only || (dual_access_probe && stream_stage == 1))
            coordinator_finish_pages();''')
replace('''            stream_next(PREDECESSOR);
            prefix_part("open");''', '''            stream_next(PREDECESSOR);
            if (stream_snapshot_probe) coordinator_record_pages();
            prefix_part("open");''')
destination.write_text(code)
