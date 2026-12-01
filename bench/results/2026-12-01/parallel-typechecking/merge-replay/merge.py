"""Generate the ownership publication and parallel syntax variants."""
import sys
from pathlib import Path

source, output = map(Path, sys.argv[1:])
code = source.read_text()

def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f"expected one occurrence of {old!r}, found {code.count(old)}")
    code = code.replace(old, new, 1)

replace("    int32_t overlap_tokens[OWN_EVENTS];", """    int32_t overlap_tokens[OWN_EVENTS];
    int32_t choice_indices[OWN_EVENTS];
    size_t choice_count;
    bool choices_ready;""")
replace("static bool reuse_join_choices, split_join_domains, compact_join_maps;",
        "static bool reuse_join_choices, split_join_domains, compact_join_maps, worker_choices;")
replace("static void native_owner_finish(GRef p, GRef c, int side) {", """static void publish_worker_choices(OwnedTape *tape);

static void native_owner_finish(GRef p, GRef c, int side) {""")
replace("""    if (side == WORKER) {
        char marker = 'W';
        assert(write(owned_fd[1], &marker, 1) == 1);""", """    if (side == WORKER) {
        if (worker_choices) publish_worker_choices(t);
        char marker = 'W';
        assert(write(owned_fd[1], &marker, 1) == 1);""")
replace("""static size_t active_choices(const OwnedTape *t, int64_t nodes, OwnedChoice *out) {""", """static OwnedChoice describe_choice(const OwnedTape *tape, int64_t base, int32_t index) {
    const OwnedEvent *event = &tape->events[index];
    const OwnerKey *key = event->function < base ? NULL :
        find_owner_key(tape->keys, tape->key_count, event->function);
    return (OwnedChoice){event->category, event->function, key, index};
}

static size_t active_choices(const OwnedTape *t, int64_t nodes, OwnedChoice *out) {""")
replace("""        bool stable = e->function < nodes;
        const OwnerKey *key = stable ? NULL : find_owner_key(t->keys, t->key_count, e->function);
        if (stable || key)
            out[n++] = (OwnedChoice){e->category, e->function, key, i};""", """        OwnedChoice row = describe_choice(t, nodes, i);
        if (row.stable < nodes || row.key) out[n++] = row;""")
replace("""    return (ChoiceList){rows, active_choices(tape, base, rows)};
}

static size_t match_choices""", """    if (!tape->choices_ready) return (ChoiceList){rows, active_choices(tape, base, rows)};
    for (size_t i = 0; i < tape->choice_count; ++i)
        rows[i] = describe_choice(tape, base, tape->choice_indices[i]);
    return (ChoiceList){rows, tape->choice_count};
}

static void publish_worker_choices(OwnedTape *tape) {
    uint64_t start = delta_ns();
    assert(!tape->choices_ready);
    ChoiceList order = new_choices(tape, owned->base[O_NODES]);
    for (size_t i = 0; i < order.count; ++i)
        tape->choice_indices[i] = order.rows[i].event;
    tape->choice_count = order.count;
    tape->choices_ready = true;
    free(order.rows);
    if (getenv("GOOSE_NATIVE_MERGE_PROFILE"))
        fprintf(stderr, "LIVE_JOIN_PUBLISH %d %zu %" PRIu64 "\\n",
                stream_stage, order.count, delta_ns() - start);
}

static size_t match_choices""")
replace("""        compact_join_maps = all || !strcmp(join, "compact");
    }
    offer_early_copy""", """        compact_join_maps = all || !strcmp(join, "compact");
    }
    worker_choices = three_checkpoints && getenv("GOOSE_NATIVE_WORKER_CHOICES");
    if (worker_choices) reuse_join_choices = true;
    offer_early_copy""")
replace("""static void state_syntax(void) {
    int table = T_C_syntax_nodes, domain = O_SYNTAX;
    const SparseDiff *d = &native_shared->tables[table];
    if (!d->count && d->worker_len == sparse_before[table].array.len) return;
    const OwnedMap *m = &native_maps[domain];
    StateRows out = state_size(table, sizeof(LiveNode), state.final[domain]);
    live_install_node_prefix((LiveNode *)out.data, native_shared->data + d->mutations,""", """static StateRows prepare_syntax(void) {
    const SparseDiff *d = &native_shared->tables[T_C_syntax_nodes];
    if (!d->count && d->worker_len == sparse_before[T_C_syntax_nodes].array.len)
        return (StateRows){0};
    return state_size(T_C_syntax_nodes, sizeof(LiveNode), state.final[O_SYNTAX]);
}

static void *apply_syntax(void *arg) {
    const StateRows out = *(const StateRows *)arg;
    if (!out.width) return NULL;
    const int table = T_C_syntax_nodes;
    const SparseDiff *d = &native_shared->tables[table];
    const OwnedMap *m = &native_maps[O_SYNTAX];
    live_install_node_prefix((LiveNode *)out.data, native_shared->data + d->mutations,""")
replace("""        memcpy(out.data + (size_t)slot * sizeof row, &row, sizeof row);
    }
}

typedef struct {
    int64_t at;
    size_t sequence;""", """        memcpy(out.data + (size_t)slot * sizeof row, &row, sizeof row);
    }
    return NULL;
}

typedef struct {
    int64_t at;
    size_t sequence;""")
replace("""    pthread_t writer, node_writer;
    bool started = false, node_started = false;
    if (parallel_apply) {""", """    pthread_t writer, node_writer, syntax_writer;
    bool started = false, node_started = false, syntax_started = false;
    StateRows syntax = prepare_syntax();
    if (syntax.width && install_mode == 2 && p->P_jobs > 3 && parallel_apply &&
        getenv("GOOSE_NATIVE_ASYNC_SYNTAX"))
        syntax_started = pthread_create(&syntax_writer, NULL, apply_syntax, &syntax) == 0;
    if (parallel_apply) {""")
replace("""    state_syntax();
    merge_part("syntax", -1, &segment);""", """    if (!syntax_started) apply_syntax(&syntax);
    merge_part("syntax", syntax_started, &segment);""")
replace("""    if (started) SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
    if (node_started || started) {""", """    if (started) SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
    if (syntax_started) SPARSE_REQUIRE(pthread_join(syntax_writer, NULL) == 0);
    if (node_started || started) {""")

output.write_text(code)
