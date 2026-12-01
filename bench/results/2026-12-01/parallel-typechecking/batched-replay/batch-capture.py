#!/usr/bin/env python3
"""Record disjoint sender and receiver intervals in one frozen compile."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('static bool reverse_slice_enabled;',
        '''static bool reverse_slice_enabled;
static bool batch_capture_match(int64_t fn);''')
replace('tag == 1 && fn == 441229 && stream_stage == 1 && owned_side == WORKER',
        'tag == 1 && stream_stage == 1 && owned_side == WORKER && batch_capture_match(fn)')
replace('tag == 2 && fn == 441229 && stream_stage == 1 && owned_side == WORKER',
        'tag == 2 && stream_stage == 1 && owned_side == WORKER && batch_capture_match(fn)')
replace('static const char *reverse_write_path;',
        '''static const char *reverse_write_path;
static int64_t batch_capture_targets[256][2];
static size_t batch_capture_count, batch_capture_active;''')
replace('''    SPARSE_REQUIRE(asprintf(&path, "%s.%s", reverse_write_path, role == 0 ? "prepare" : "complete") > 0);''',
        '''    SPARSE_REQUIRE(batch_capture_active > 0);
    int64_t label = batch_capture_targets[batch_capture_active - 1][1];
    SPARSE_REQUIRE(asprintf(&path, "%s.%" PRId64 ".%s", reverse_write_path, label,
                            role == 0 ? "prepare" : "complete") > 0);''')
replace('static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {',
        r'''static void batch_capture_load(void) {
    const char *path = getenv("GOOSE_NATIVE_REVERSE_TARGETS");
    SPARSE_REQUIRE(path);
    FILE *f = fopen(path, "re");
    SPARSE_REQUIRE(f);
    int64_t send, receive;
    int scanned;
    while ((scanned = fscanf(f, "%" SCNd64 " %" SCNd64, &send, &receive)) == 2) {
        SPARSE_REQUIRE(batch_capture_count < sizeof batch_capture_targets / sizeof batch_capture_targets[0] &&
                       send >= 0 && receive >= 0);
        batch_capture_targets[batch_capture_count][0] = send;
        batch_capture_targets[batch_capture_count++][1] = receive;
    }
    SPARSE_REQUIRE(scanned == EOF && batch_capture_count && fclose(f) == 0);
}

static size_t batch_capture_slot(int64_t fn) {
    int role = reverse_role();
    if (role < 0) return 0;
    for (size_t i = 0; i < batch_capture_count; ++i)
        if (batch_capture_targets[i][role] == fn) return i + 1;
    return 0;
}

static bool batch_capture_match(int64_t fn) {
    return batch_capture_slot(fn) != 0;
}

static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {''')
start = source.index('    int role = reverse_role();', source.index('static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {'))
end = source.index('static void reverse_move_row', start)
source = source[:start] + r'''    if (batch_capture_active) return;
    batch_capture_active = batch_capture_slot(fn);
    SPARSE_REQUIRE(batch_capture_active);
    reverse_write_track(p, c, lengths);
}

static void reverse_slice_leave(int64_t fn, const OwnedEvent *event) {
    if (batch_capture_slot(fn) != batch_capture_active || !batch_capture_active) return;
    int role = reverse_role();
    reverse_write_state(checkpoint_program, checkpoint_checker, role, event);
    fprintf(stderr, "LIVE_BATCH_CAPTURE %d %" PRId64 " %" PRId64 "\n",
            role, fn, batch_capture_targets[batch_capture_active - 1][1]);
    batch_capture_active = 0;
}

''' + source[end:]
replace('''    reverse_slice_enabled = reverse_write_path || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;
    if (reverse_slice_enabled)
        reverse_slices = stream_mapping(2 * sizeof *reverse_slices);''',
        '''    reverse_slice_enabled = reverse_write_path != NULL;
    if (reverse_slice_enabled) batch_capture_load();''')
replace('static void reverse_slice_audit(void) {',
        '''static void reverse_slice_audit(void) {
    if (!reverse_slices) return;''')
args.output.write_text(source)
