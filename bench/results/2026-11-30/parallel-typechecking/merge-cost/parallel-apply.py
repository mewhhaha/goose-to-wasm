#!/usr/bin/env python3
"""Move independent packet writes off the coordinating checker thread."""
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


replace('''static void state_merge_plain(int table, int domain) {
    const SparseDiff *d = &native_shared->tables[table];
    int64_t prefix = sparse_before[table].array.len, prior = state.before[table].len;
    if (!d->count && d->worker_len == prefix) return;''', '''typedef struct {
    int table, domain, by;
    int64_t prefix, prior, size;
    StateRows out;
} PlainPlan;

static PlainPlan state_prepare_plain(int table, int domain) {
    const SparseDiff *d = &native_shared->tables[table];
    int64_t prefix = sparse_before[table].array.len, prior = state.before[table].len;
    if (!d->count && d->worker_len == prefix) return (PlainPlan){0};''')
replace('''    StateRows out = state_size(table, (int64_t)width, size);
    uint8_t empty[SPARSE_WIDTH], changed[SPARSE_WIDTH];''', '''    StateRows out = state_size(table, (int64_t)width, size);
    return (PlainPlan){table, domain, by, prefix, prior, size, out};
}

static void state_apply_plain(const PlainPlan *plan) {
    int table = plan->table, domain = plan->domain, by = plan->by;
    int64_t prefix = plan->prefix, prior = plan->prior, size = plan->size;
    StateRows out = plan->out;
    size_t width = (size_t)out.width;
    const SparseDiff *d = &native_shared->tables[table];
    uint8_t empty[SPARSE_WIDTH], changed[SPARSE_WIDTH];''')
replace('/* Rebuild IDs and indexes that depend on publication order. */', '''static void state_merge_plain(int table, int domain) {
    PlainPlan plan = state_prepare_plain(table, domain);
    if (plan.out.width) state_apply_plain(&plan);
}

/* Rebuild IDs and indexes that depend on publication order. */''')
replace('static int64_t live_projected_len;', '''static int64_t live_projected_len;

static bool parallel_apply;

typedef struct {
    const SparseDiff *packet;
    const OwnedMap *map;
    LiveAppends appends;
    int64_t prior_len;
    uint64_t mapping_ns, storage_ns;
} NodeApply;
static NodeApply pending_nodes;

static void apply_node_plan(const NodeApply *plan) {
    const SparseDiff *packet = plan->packet;
    const OwnedMap *map = plan->map;
    uint64_t start = delta_ns();
    live_install_node_prefix(live_projected, native_shared->data + packet->mutations,
                             native_shared->data + packet->appended, packet->count, map->first);
    uint64_t prefix = delta_ns();
    SPARSE_REQUIRE(native_shared->node_tags <= native_shared->bytes &&
                   (size_t)(map->wlen - map->first) ==
                       native_shared->syntax_tags - native_shared->node_tags);
    const uint8_t *tags = native_shared->data + native_shared->node_tags;
    for (int64_t i = map->first; i < map->wlen; ++i) {
        int64_t target = map->alias[i - map->first];
        if (target >= plan->prior_len) {
            LiveNode row;
            memcpy(&row, live_append(plan->appends, i), sizeof row);
            live_projected[target] = live_move_node(row, tags[i - map->first]);
        }
    }
    fprintf(stderr,
            "LIVE_NODE_PROJECT %" PRId64 " %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64
            " %" PRIu64 " %" PRIu64 "\\n",
            live_projected_len, packet->count, live_projected_len - plan->prior_len,
            plan->mapping_ns, plan->storage_ns, prefix - start, delta_ns() - prefix);
}''')
start = s.index('    uint64_t t2 = delta_ns();', s.index('static void live_project_nodes('))
end = s.index('\n}', start)
s = s[:start] + '''    pending_nodes = (NodeApply){packet, map, appends, prior.len, t1 - t0, delta_ns() - t1};
    if (!parallel_apply) apply_node_plan(&pending_nodes);''' + s[end:]
replace('''    state.p = p;
    state.c = c;
    live_ordered_path''', '''    state.p = p;
    state.c = c;
    parallel_apply = ((DeltaProgram *)g_address(p))->P_jobs > 1 &&
                     getenv("GOOSE_NATIVE_PARALLEL_APPLY");
    live_ordered_path''')
replace('static bool profile_state_parts;', '''static const int concurrent_tables[] = {
    T_C_effect_lists, T_C_return_root_lists, T_C_root_nodes, T_C_syntax_lookup,
    T_C_environment_heads, T_C_root_symbols,
};
typedef struct {
    PlainPlan plans[sizeof concurrent_tables / sizeof *concurrent_tables];
} ConcurrentApply;

static bool concurrent_table(int table) {
    for (size_t i = 0; i < sizeof concurrent_tables / sizeof *concurrent_tables; ++i)
        if (table == concurrent_tables[i]) return true;
    return false;
}

static void *apply_concurrent(void *arg) {
    const ConcurrentApply *group = arg;
    apply_node_plan(&pending_nodes);
    for (size_t i = 0; i < sizeof group->plans / sizeof *group->plans; ++i)
        if (group->plans[i].out.width) state_apply_plain(&group->plans[i]);
    return NULL;
}

static bool profile_state_parts;''')
replace('''    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++) {
        state_merge_plain(domains[i].table, domains[i].domain);
        merge_part("rows", domains[i].table, &segment);
    }
    dump_dependencies("projected", state.p, state.c, true);''', '''    ConcurrentApply concurrent;
    pthread_t writer;
    bool started = false;
    if (parallel_apply) {
        for (size_t i = 0; i < sizeof concurrent.plans / sizeof *concurrent.plans; ++i)
            concurrent.plans[i] = state_prepare_plain(concurrent_tables[i], -1);
        started = pthread_create(&writer, NULL, apply_concurrent, &concurrent) == 0;
        if (!started) apply_concurrent(&concurrent);
        merge_part("prepare_concurrent", -1, &segment);
    }
    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++) {
        if (parallel_apply && concurrent_table(domains[i].table)) continue;
        state_merge_plain(domains[i].table, domains[i].domain);
        merge_part("rows", domains[i].table, &segment);
    }''')
replace('''    state_spec_index();
    merge_part("spec_index", -1, &segment);''', '''    if (started) {
        SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
        merge_part("join_concurrent", -1, &segment);
        fprintf(stderr, "LIVE_PARALLEL_APPLY %d\\n", stream_stage);
    }
    dump_dependencies("projected", state.p, state.c, true);
    state_spec_index();
    merge_part("spec_index", -1, &segment);''')
args.output.write_text(s)
