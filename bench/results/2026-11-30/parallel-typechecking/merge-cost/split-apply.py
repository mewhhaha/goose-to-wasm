#!/usr/bin/env python3
"""Assign independent packet writes to the two available merge helpers."""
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


replace('static bool parallel_apply;', 'static bool parallel_apply, split_apply;')
replace('''    parallel_apply = ((DeltaProgram *)g_address(p))->P_jobs > 1 &&
                     getenv("GOOSE_NATIVE_PARALLEL_APPLY");''', '''    int64_t jobs = ((DeltaProgram *)g_address(p))->P_jobs;
    parallel_apply = jobs > 1 && getenv("GOOSE_NATIVE_PARALLEL_APPLY");
    split_apply = parallel_apply && jobs > 2 && getenv("GOOSE_NATIVE_SPLIT_APPLY");''')
replace('''typedef struct {
    PlainPlan plans[sizeof concurrent_tables / sizeof *concurrent_tables];
} ConcurrentApply;

static bool concurrent_table(int table) {
    for''', '''static const int concurrent_value_tables[][2] = {
    {T_C_roots, O_ROOTS}, {T_C_effects, O_EFFECTS}, {T_C_return_roots, O_RETURNS},
};
typedef struct {
    PlainPlan plans[sizeof concurrent_tables / sizeof *concurrent_tables +
                    sizeof concurrent_value_tables / sizeof *concurrent_value_tables];
    size_t count;
    bool nodes;
} ConcurrentApply;

static bool concurrent_table(int table) {
    if (split_apply) {
        for (size_t i = 0; i < sizeof concurrent_value_tables / sizeof *concurrent_value_tables; ++i)
            if (table == concurrent_value_tables[i][0]) return true;
    }
    for''')
replace('''    apply_node_plan(&pending_nodes);
    for (size_t i = 0; i < sizeof group->plans / sizeof *group->plans; ++i)''', '''    if (group->nodes) apply_node_plan(&pending_nodes);
    for (size_t i = 0; i < group->count; ++i)''')
replace('''    ConcurrentApply concurrent;
    pthread_t writer;
    bool started = false;
    if (parallel_apply) {
        for (size_t i = 0; i < sizeof concurrent.plans / sizeof *concurrent.plans; ++i)
            concurrent.plans[i] = state_prepare_plain(concurrent_tables[i], -1);
        started = pthread_create(&writer, NULL, apply_concurrent, &concurrent) == 0;
        if (!started) apply_concurrent(&concurrent);
        merge_part("prepare_concurrent", -1, &segment);
    }''', '''    ConcurrentApply concurrent = {.nodes = !split_apply}, node_only = {.nodes = true};
    pthread_t writer, node_writer;
    bool started = false, node_started = false;
    if (parallel_apply) {
        if (split_apply) {
            node_started = pthread_create(&node_writer, NULL, apply_concurrent, &node_only) == 0;
            if (!node_started) apply_concurrent(&node_only);
        }
        for (size_t i = 0; i < sizeof concurrent_tables / sizeof *concurrent_tables; ++i)
            concurrent.plans[concurrent.count++] = state_prepare_plain(concurrent_tables[i], -1);
        if (split_apply) {
            for (size_t i = 0; i < sizeof concurrent_value_tables / sizeof *concurrent_value_tables; ++i)
                concurrent.plans[concurrent.count++] =
                    state_prepare_plain(concurrent_value_tables[i][0], concurrent_value_tables[i][1]);
        }
        started = pthread_create(&writer, NULL, apply_concurrent, &concurrent) == 0;
        if (!started) apply_concurrent(&concurrent);
        merge_part("prepare_concurrent", -1, &segment);
    }''')
replace('''    if (started) {
        SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
        merge_part("join_concurrent", -1, &segment);
        fprintf(stderr, "LIVE_PARALLEL_APPLY %d\\n", stream_stage);
    }''', '''    if (node_started) SPARSE_REQUIRE(pthread_join(node_writer, NULL) == 0);
    if (started) SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
    if (node_started || started) {
        merge_part("join_concurrent", -1, &segment);
        fprintf(stderr, "LIVE_PARALLEL_APPLY %d %d\\n", stream_stage,
                (int)node_started + (int)started);
    }''')
args.output.write_text(s)
