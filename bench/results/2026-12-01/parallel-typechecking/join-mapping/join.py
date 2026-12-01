#!/usr/bin/env python3
"""Reuse owner keys, shard mapping by domain, and omit unpublished scratch maps."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static bool three_checkpoints;', '''static bool three_checkpoints;
static bool reuse_join_choices, split_join_domains, compact_join_maps;
static int join_jobs = 1;''')
replace('''static size_t match_tapes(OwnerPair *result, const OwnedTape *worker,
                          const OwnedTape *prior, int64_t base) {
    OwnedChoice *w = calloc((size_t)worker->count, sizeof *w);
    OwnedChoice *p = calloc((size_t)prior->count, sizeof *p);
    assert(w && p);
    size_t wn = active_choices(worker, base, w);
    size_t pn = active_choices(prior, base, p);''',
        '''typedef struct {
    OwnedChoice *rows;
    size_t count;
} ChoiceList;

static ChoiceList accepted_open_choices, accepted_complete_choices;

static ChoiceList new_choices(const OwnedTape *tape, int64_t base) {
    OwnedChoice *rows = malloc(((size_t)tape->count + 1) * sizeof *rows);
    assert(rows);
    return (ChoiceList){rows, active_choices(tape, base, rows)};
}

static size_t match_choices(OwnerPair *result, ChoiceList left, ChoiceList right) {
    const OwnedChoice *w = left.rows, *p = right.rows;
    size_t wn = left.count, pn = right.count;''')
replace('''    free(w);
    free(p);
    return size;
}

typedef struct {
    const OwnedEvent *events;''',
        '''    return size;
}

static size_t match_tapes(OwnerPair *result, const OwnedTape *worker,
                          const OwnedTape *prior, int64_t base) {
    ChoiceList left = new_choices(worker, base), right = new_choices(prior, base);
    size_t size = match_choices(result, left, right);
    free(left.rows);
    free(right.rows);
    return size;
}

typedef struct {
    const OwnedEvent *events;''')
replace('''    assert(m.first <= m.wlen && m.first <= m.plen);
    size_t left''', '''    assert(m.first <= m.wlen && m.first <= m.plen);
    // These are checker work queues and edge counts. The projection either
    // discards the scratch rows or rebuilds edges from the frame map.
    if (compact_join_maps && (domain == O_INTEGER || domain == O_INTERVAL || domain == O_EDGES))
        return m;
    size_t left''')
replace('static void body_frame_profile(', '''typedef struct {
    const OwnerPair *pairs, *first, *complete;
    size_t count, first_count, complete_count;
    int order[O_COUNT];
    size_t next;
} JoinDomains;

static void map_one_domain(const JoinDomains *plan, int domain) {
    native_maps[domain] = alias_domain(domain, plan->pairs, plan->count, plan->first, plan->first_count,
                                       plan->complete, plan->complete_count);
}

static void *map_join_domains(void *context) {
    JoinDomains *plan = context;
    for (;;) {
        size_t index = __atomic_fetch_add(&plan->next, 1, __ATOMIC_RELAXED);
        if (index >= O_COUNT) return NULL;
        map_one_domain(plan, plan->order[index]);
    }
}

static void map_all_domains(JoinDomains *plan, int jobs) {
    if (!split_join_domains || jobs <= 1 || checkpoint_map_input) {
        for (int i = 0; i < O_COUNT; i++) map_one_domain(plan, i);
        return;
    }
    const OwnedTape *worker = &owned->side[WORKER];
    // Schedule the dense arrays first so that the last thread does not
    // inherit an entire node or flow map after the other threads finish.
    for (int i = 0; i < O_COUNT; i++) {
        int position = i;
        while (position > 0 &&
               worker->lengths[i] - owned->base[i] >
               worker->lengths[plan->order[position - 1]] - owned->base[plan->order[position - 1]]) {
            plan->order[position] = plan->order[position - 1];
            position--;
        }
        plan->order[position] = i;
    }
    pthread_t workers[3];
    int started = 0;
    while (started < 3 && started + 1 < jobs &&
           pthread_create(&workers[started], NULL, map_join_domains, plan) == 0)
        started++;
    map_join_domains(plan);
    for (int i = 0; i < started; i++) assert(pthread_join(workers[i], NULL) == 0);
    fprintf(stderr, "LIVE_JOIN_DOMAIN_WORKERS %d\\n", started + 1);
}

static void body_frame_profile(''')
replace('''    size_t count = match_tapes(pairs, &owned->side[WORKER],
                               &owned->side[PREDECESSOR], owned->base[O_NODES]);''',
        '''    ChoiceList choices = {0};
    size_t count;
    if (reuse_join_choices) {
        choices = new_choices(&owned->side[WORKER], owned->base[O_NODES]);
        ChoiceList predecessor = new_choices(&owned->side[PREDECESSOR], owned->base[O_NODES]);
        count = match_choices(pairs, choices, predecessor);
        free(predecessor.rows);
    } else {
        count = match_tapes(pairs, &owned->side[WORKER],
                            &owned->side[PREDECESSOR], owned->base[O_NODES]);
    }''')
replace('''        first_count = match_tapes(first_pairs, &owned->side[WORKER],
                                  &first_accepted_owners->side[WORKER], owned->base[O_NODES]);''',
        '''        if (reuse_join_choices) {
            assert(accepted_open_choices.rows);
            first_count = match_choices(first_pairs, choices, accepted_open_choices);
        } else {
            first_count = match_tapes(first_pairs, &owned->side[WORKER],
                                      &first_accepted_owners->side[WORKER], owned->base[O_NODES]);
        }''')
replace('''        complete_count = match_tapes(complete_pairs, &owned->side[WORKER],
                                     &complete_accepted_owners->side[WORKER], owned->base[O_NODES]);''',
        '''        if (reuse_join_choices) {
            assert(accepted_complete_choices.rows);
            complete_count = match_choices(complete_pairs, choices, accepted_complete_choices);
        } else {
            complete_count = match_tapes(complete_pairs, &owned->side[WORKER],
                                          &complete_accepted_owners->side[WORKER], owned->base[O_NODES]);
        }''')
replace('''    uint64_t matched = delta_ns();
    open_checkpoint_map();
    for (int i = 0; i < O_COUNT; i++)
        native_maps[i] = alias_domain(i, pairs, count, first_pairs, first_count,
                                      complete_pairs, complete_count);''',
        '''    if (reuse_join_choices) {
        if (stream_stage == 0)
            accepted_open_choices = choices;
        else if (stream_target == 1037136)
            accepted_complete_choices = choices;
        else
            free(choices.rows);
    }
    uint64_t matched = delta_ns();
    open_checkpoint_map();
    JoinDomains plan = { .pairs = pairs, .first = first_pairs, .complete = complete_pairs,
                         .count = count, .first_count = first_count, .complete_count = complete_count };
    map_all_domains(&plan, join_jobs);''')
replace('''    for (int i = 0; i < O_COUNT; i++)
        report_alias(i, &native_maps[i]);''',
        '''    if (!compact_join_maps || getenv("GOOSE_NATIVE_JOIN_MAP_TRACE")) {
        uint64_t report_start = delta_ns();
        for (int i = 0; i < O_COUNT; i++)
            if (native_maps[i].alias) report_alias(i, &native_maps[i]);
        fprintf(stderr, "LIVE_ALIAS_REPORT %" PRIu64 "\\n", delta_ns() - report_start);
    }''')
replace('''            OwnedMap *m = &native_maps[domain];
            OwnerSpan a = owner_span(w, wi, domain)''',
        '''            OwnedMap *m = &native_maps[domain];
            if (!m->alias) continue;
            OwnerSpan a = owner_span(w, wi, domain)''')
replace('''        int64_t next = m->plen;
        for (int64_t i = 0; i < m->wlen - m->first; i++) {''',
        '''        int64_t next = m->plen;
        for (int64_t i = 0; m->alias && i < m->wlen - m->first; i++) {''')
replace('''static void stream_forget_map(void) {
    if (complete_accepted_owners)''',
        '''static void stream_forget_map(void) {
    free(accepted_open_choices.rows);
    free(accepted_complete_choices.rows);
    accepted_open_choices = (ChoiceList){0};
    accepted_complete_choices = (ChoiceList){0};
    if (complete_accepted_owners)''')
replace('''    if (three_checkpoints) {
        SPARSE_REQUIRE(prepare_inputs && deferred_prepare_prefix''',
        '''    const char *join = getenv("GOOSE_NATIVE_JOIN_PLAN");
    if (join) {
        SPARSE_REQUIRE(three_checkpoints && (!strcmp(join, "reuse") || !strcmp(join, "parallel") ||
                       !strcmp(join, "compact") || !strcmp(join, "all")));
        join_jobs = (int)((const DeltaProgram *)g_address(p))->P_jobs;
        bool all = !strcmp(join, "all");
        reuse_join_choices = all || !strcmp(join, "reuse");
        split_join_domains = all || !strcmp(join, "parallel");
        compact_join_maps = all || !strcmp(join, "compact");
    }
    if (three_checkpoints) {
        SPARSE_REQUIRE(prepare_inputs && deferred_prepare_prefix''')
args.output.write_text(source)
