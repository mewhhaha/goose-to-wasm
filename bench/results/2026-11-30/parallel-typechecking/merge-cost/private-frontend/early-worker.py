#!/usr/bin/env python3
"""Run the completing worker from a private frontend started before parsing."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('int main(int argc,char **argv){g_raise_main_stack();g_argc=argc;g_argv=argv;g_initialize();g_fn3(g_global_regions);return 0;}', '''static void spawn_private_frontend(void);
static void finish_private_frontend(void);
int main(int argc,char **argv){
    g_raise_main_stack();g_argc=argc;g_argv=argv;
    spawn_private_frontend();
    g_initialize();g_fn3(g_global_regions);
    finish_private_frontend();
    return 0;
}''')
replace('static const uint8_t *owner_cursors[O_COUNT];', '''static const uint8_t *owner_cursors[O_COUNT];
static pid_t early_pid;
static bool early_child, early_frontend;
static int64_t early_owner_base[O_COUNT];''')
replace('t->key_count = owner_keys(&state, owned->base, t->keys);', '''t->key_count = owner_keys(&state, early_child ? early_owner_base : owned->base, t->keys);''')
replace('static bool root_transferred;', '''typedef struct {
    int64_t lengths[DELTA_TABLES];
    int64_t watches[DELTA_TABLES];
    int64_t widths[DELTA_TABLES];
    int64_t cursors[O_COUNT];
    int64_t call, target;
    uint64_t launch;
} EarlyShape;

static EarlyShape *early_shapes;
static SparseExchange *early_packet;
static OwnedHandoff *early_owners;
static LookWork *early_result;
static int early_owner_pipe[2], early_packet_pipe[2], early_append_fd;

static void finish_private_frontend(void) {
    if (early_child) _exit(94);
    if (early_pid <= 0) return;
    pid_t pid;
    do { pid = waitpid(early_pid, NULL, 0); } while (pid < 0 && errno == EINTR);
    early_pid = 0;
}

static void spawn_private_frontend(void) {
    if (!getenv("GOOSE_NATIVE_PRIVATE_FRONTEND") || !getenv("GOOSE_LEASE_LOOKAHEAD")) return;
    SPARSE_REQUIRE(getenv("GOOSE_NATIVE_CHECKPOINT_ORDERED_PRELUDE") &&
                   !getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_INPUT"));
    early_frontend = true;
    early_shapes = stream_mapping(2 * sizeof *early_shapes);
    early_packet = stream_mapping(sizeof *early_packet);
    early_owners = stream_mapping(sizeof *early_owners);
    early_result = stream_mapping(sizeof *early_result);
    SPARSE_REQUIRE(pipe(early_owner_pipe) == 0 && pipe(early_packet_pipe) == 0);
    early_append_fd = memfd_create("goose-private-appends", MFD_CLOEXEC);
    SPARSE_REQUIRE(early_append_fd >= 0);
    early_pid = fork();
    SPARSE_REQUIRE(early_pid >= 0);
    early_child = early_pid == 0;
    int unused = early_child ? 0 : 1;
    SPARSE_REQUIRE(close(early_owner_pipe[unused]) == 0 && close(early_packet_pipe[unused]) == 0);
    early_owner_pipe[unused] = early_packet_pipe[unused] = -1;
    if (!early_child) SPARSE_REQUIRE(atexit(finish_private_frontend) == 0);
}

static void record_early_shape(int64_t call, int64_t target) {
    EarlyShape *shape = &early_shapes[early_child ? 1 : 0];
    for (size_t table = 0; table < DELTA_TABLES; table++) {
        const SparseBefore *meta = &sparse_before[table];
        shape->lengths[table] = meta->array.len;
        shape->watches[table] = meta->watch;
        shape->widths[table] = meta->width;
    }
    memcpy(shape->cursors, owned->base, sizeof shape->cursors);
    shape->call = call;
    shape->target = target;
    shape->launch = delta_ns();
}

static bool early_shape_matches(void) {
    const EarlyShape *a = &early_shapes[0], *b = &early_shapes[1];
    if (memcmp(a, b, offsetof(EarlyShape, launch))) {
        fputs("LIVE_PRIVATE_FRONTEND_SHAPE_MISMATCH\\n", stderr);
        return false;
    }
    fprintf(stderr, "LIVE_PRIVATE_FRONTEND_READY %" PRId64 "\\n",
            (int64_t)b->launch - (int64_t)a->launch);
    return true;
}

static bool root_transferred;''')
replace('''    stream_owners = stream_mapping(sizeof *owned);
    stream_packet = stream_mapping(sizeof *native_shared);''', '''    if (early_frontend) {
        SPARSE_REQUIRE(prelude_only && ordered_prelude_count && !root_input && append_fd >= 0);
        stream_owners = early_owners;
        stream_packet = early_packet;
        stream_result = early_result;
        memcpy(early_child ? early_owner_base : stream_owners->base, owned->base, sizeof owned->base);
        memcpy(stream_owner_fd, early_owner_pipe, sizeof stream_owner_fd);
        memcpy(stream_packet_fd, early_packet_pipe, sizeof stream_packet_fd);
        second_append_fd = early_append_fd;
        if (early_child) SPARSE_REQUIRE(ftruncate(second_append_fd, (off_t)append_file_size()) == 0);
        return;
    }
    stream_owners = stream_mapping(sizeof *owned);
    stream_packet = stream_mapping(sizeof *native_shared);''')
replace('''    if (n != 1 || marker != 'W') return false;
    if (profile_body_frames)''', '''    if (n != 1 || marker != 'W') return false;
    if (early_frontend && !early_shape_matches()) return false;
    if (profile_body_frames)''')
replace('static bool early_child, early_frontend;', '''static bool early_child, early_frontend;
static bool early_shape_matches(void);''')
replace('''    second_worker = fork();
    SPARSE_REQUIRE(second_worker >= 0);
    if (second_worker != 0) return;''', '''    if (early_frontend) {
        if (!early_child) {
            second_worker = early_pid;
            early_pid = 0;
            return;
        }
    } else {
        second_worker = fork();
        SPARSE_REQUIRE(second_worker >= 0);
        if (second_worker != 0) return;
    }''')
replace('''        stream_prepare(p);
        g_cpool_shutdown();
        start_complete_worker''', '''        stream_prepare(p);
        if (early_frontend) record_early_shape(node, target);
        g_cpool_shutdown();
        start_complete_worker''')
replace('''        if (prelude_only) {
            coordinator_prepare_pages();
            begin_huge_restore(p, c);
        }''', '''        if (prelude_only && !early_frontend) {
            coordinator_prepare_pages();
            begin_huge_restore(p, c);
        }''')
replace('if (prelude_only && stream_stage == 1) restore_dense_pages(p, c);',
        'if (prelude_only && stream_stage == 1 && !early_frontend) restore_dense_pages(p, c);')
args.output.write_text(s)
