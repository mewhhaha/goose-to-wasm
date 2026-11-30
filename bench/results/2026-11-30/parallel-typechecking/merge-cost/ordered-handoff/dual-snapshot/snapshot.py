#!/usr/bin/env python3
"""Share one immutable launch image between both independent checker workers."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """static bool worker_access_probe;
static uint8_t *worker_access[DELTA_TABLES];""",
    """static bool worker_access_probe;
static int worker_access_stage = -1;
static uint8_t *worker_access[DELTA_TABLES];""",
)
replace(
    """            if (kind) fprintf(stderr, "LIVE_WORKER_ACCESS %zu %zu %zu %u\\n", table, first, end, kind);""",
    """            if (kind && worker_access_stage >= 0)
                fprintf(stderr, "LIVE_DUAL_ACCESS %d %zu %zu %zu %u\\n",
                        worker_access_stage, table, first, end, kind);
            else if (kind)
                fprintf(stderr, "LIVE_WORKER_ACCESS %zu %zu %zu %u\\n", table, first, end, kind);""",
)
replace(
    """        fprintf(stderr, "LIVE_WORKER_ACCESS_TABLE %zu %zu\\n", table, count);""",
    """        if (worker_access_stage >= 0)
            fprintf(stderr, "LIVE_DUAL_ACCESS_TABLE %d %zu %zu\\n", worker_access_stage, table, count);
        else fprintf(stderr, "LIVE_WORKER_ACCESS_TABLE %zu %zu\\n", table, count);""",
)
replace(
    """    native_finish(checkpoint_program, checkpoint_checker);
    if (stream_packet && freeze_appends) freeze_worker_appends();""",
    """    native_finish(checkpoint_program, checkpoint_checker);
    if (worker_access_stage >= 0) report_worker_access();
    if (stream_packet && freeze_appends) freeze_worker_appends();""",
)
replace(
    """static bool worker_pages_enabled;""",
    """static bool worker_pages_enabled, dual_snapshot, dual_access_probe;""",
)
replace(
    """            void *image = mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                               MAP_SHARED | MAP_ANONYMOUS, -1, 0);""",
    """            int sharing = dual_snapshot ? MAP_PRIVATE : MAP_SHARED;
            void *image = mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                               sharing | MAP_ANONYMOUS, -1, 0);""",
)
replace(
    """    hybrid_sparse = getenv("GOOSE_NATIVE_WORKER_HYBRID") != NULL;
    hybrid_worker = hybrid_sparse && getenv("GOOSE_NATIVE_HYBRID_IN_WORKER");""",
    """    hybrid_sparse = getenv("GOOSE_NATIVE_WORKER_HYBRID") != NULL;
    hybrid_worker = !dual_snapshot && hybrid_sparse && getenv("GOOSE_NATIVE_HYBRID_IN_WORKER");""",
)
replace(
    """    bool sparse = inherit_plan ? stage_inherited_holes(inherit_plan, ((DeltaProgram *)g_address(p))->P_jobs) :
        replica_plan && stage_worker_replicas(replica_plan, ((DeltaProgram *)g_address(p))->P_jobs);""",
    """    bool sparse = dual_snapshot || (inherit_plan ?
        stage_inherited_holes(inherit_plan, ((DeltaProgram *)g_address(p))->P_jobs) :
        replica_plan && stage_worker_replicas(replica_plan, ((DeltaProgram *)g_address(p))->P_jobs));""",
)
replace(
    """            if (sparse) drop_worker_replicas();
            if (isolated) finish_worker_isolation(true);""",
    """            if (sparse && !dual_snapshot) drop_worker_replicas();
            if (isolated) finish_worker_isolation(true);""",
)
replace(
    """    native_track();
    if (sparse) protect_worker_holes();""",
    """    if (dual_access_probe) worker_access_stage = 1;
    native_track();
    if (sparse) protect_worker_holes();""",
)
replace(
    """        g_cpool_shutdown();
        start_complete_worker(base, p, c, check);""",
    """        g_cpool_shutdown();
        dual_access_probe = independent_complete && !prelude_only &&
                            getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                            getenv("GOOSE_NATIVE_WRITE_INVENTORY");
        const char *dual_plan = getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");
        if (dual_plan && independent_complete && !prelude_only && !early_frontend) {
            uint64_t began = delta_ns();
            dual_snapshot = true;
            if (getenv("GOOSE_NATIVE_WORKER_HYBRID"))
                dual_snapshot = stage_inherited_holes(dual_plan, program->P_jobs);
            else
                dual_snapshot = stage_worker_replicas(dual_plan, program->P_jobs);
            if (dual_snapshot)
                fprintf(stderr, "LIVE_DUAL_SNAPSHOT %" PRIu64 "\\n", delta_ns() - began);
        }
        start_complete_worker(base, p, c, check);""",
)
replace(
    """            } else {
                native_track();
            }
            if (native_shared) native_shared->work_start = delta_ns();""",
    """            } else {
                if (dual_snapshot) install_worker_replicas();
                if (dual_access_probe) worker_access_stage = 0;
                native_track();
                if (dual_snapshot) protect_worker_holes();
            }
            if (native_shared) native_shared->work_start = delta_ns();""",
)
replace(
    """        if (root_input) SPARSE_REQUIRE(close(root_signal[0]) == 0 && close(root_signal[1]) == 0);
        owner_enter('P');""",
    """        if (dual_snapshot) drop_worker_replicas();
        if (root_input) SPARSE_REQUIRE(close(root_signal[0]) == 0 && close(root_signal[1]) == 0);
        owner_enter('P');""",
)
replace(
    """        if (prelude_only) begin_packet_prepare();
        if (prelude_only && !early_frontend && !worker_pages_enabled) {""",
    """        if (prelude_only) begin_packet_prepare();
        if (dual_access_probe) coordinator_prepare_pages();
        if (prelude_only && !early_frontend && !worker_pages_enabled) {""",
)
replace(
    """        if (prelude_only) coordinator_finish_pages();
        report_data_pages("parallel-before", p, c);""",
    """        if (prelude_only || (dual_access_probe && stream_stage == 1))
            coordinator_finish_pages();
        report_data_pages("parallel-before", p, c);""",
)
replace(
    """            stream_accept_first(p, c);
            if (independent_complete) {""",
    """            stream_accept_first(p, c);
            if (checkpoint_span_enabled) {
                CheckpointSpan end;
                checkpoint_span_read(&end);
                checkpoint_span_line("first-prefix", checkpoint_launch, checkpoint_demand);
                checkpoint_span_line("first-join", checkpoint_demand, end);
            }
            if (independent_complete) {""",
)
replace(
    "    bool shared = getenv(\"GOOSE_NATIVE_SHARED_REPLICA\") != NULL;",
    "    bool shared = !dual_snapshot && getenv(\"GOOSE_NATIVE_SHARED_REPLICA\") != NULL;",
)
args.output.write_text(source)
