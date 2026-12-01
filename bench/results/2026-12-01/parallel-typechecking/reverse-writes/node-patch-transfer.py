#!/usr/bin/env python3
"""Verify a live transfer of the inherited-node patch at the checker boundary."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('''static ReverseRelocation reverse_relocation;

static int64_t live_node_id''',
        '''static ReverseRelocation reverse_relocation;
static bool reverse_node_trace;
static int64_t reverse_node_tracing = -1;

static int64_t live_node_id''')
replace('''        if (id >= m->base[domain])
            (*m->external)++;''',
        r'''        if (id >= m->base[domain]) {
            if (reverse_node_trace && reverse_node_tracing >= 0)
                fprintf(stderr, "LIVE_REVERSE_NODE_EXTERNAL %" PRId64 " %d %" PRId64 "\n",
                        reverse_node_tracing, domain, id);
            (*m->external)++;
        }''')

replace('static ReverseSlice *reverse_slices;',
        r'''static ReverseSlice *reverse_slices;

enum { REVERSE_PATCH_LIMIT = 8192 };
typedef struct {
    uint32_t node;
    uint8_t tags;
    LiveNode before, after;
} ReverseNodePatch;
static ReverseNodePatch *reverse_node_patch;
static size_t reverse_node_count;
static LiveNode reverse_node_prediction[REVERSE_PATCH_LIMIT];
static bool reverse_node_guarded, reverse_node_compares;

static void reverse_init_patch(void) {
    const char *path = getenv("GOOSE_NATIVE_REVERSE_NODE_SCOPE");
    if (!path) return;
    reverse_node_trace = getenv("GOOSE_NATIVE_REVERSE_NODE_TRACE") != NULL;
    FILE *file = fopen(path, "re");
    SPARSE_REQUIRE(file);
    reverse_node_patch = stream_mapping(REVERSE_PATCH_LIMIT * sizeof *reverse_node_patch);
    uint32_t node = 0;
    int status;
    while ((status = fscanf(file, "%" SCNu32, &node)) == 1) {
        SPARSE_REQUIRE(reverse_node_count < REVERSE_PATCH_LIMIT &&
                       (!reverse_node_count || node > reverse_node_patch[reverse_node_count - 1].node));
        reverse_node_patch[reverse_node_count++].node = node;
    }
    SPARSE_REQUIRE(status == EOF && !ferror(file) && reverse_node_count > 0);
    SPARSE_REQUIRE(fclose(file) == 0);
}

static void reverse_predict_patch(OwnerRows nodes, const ReverseSlice *s,
                                  const int64_t *at, bool ready) {
    if (!reverse_node_patch) return;
    reverse_node_guarded = false;
    reverse_node_compares = false;
    if (!ready) {
        fprintf(stderr, "LIVE_REVERSE_NODE_PREDICT late %zu 0 0 0\n", reverse_node_count);
        return;
    }
    uint64_t start = delta_ns();
    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = s->base[d] < owned->base[d] ? s->base[d] : owned->base[d];
    size_t entry_mismatch = 0, external_rows = 0;
    for (size_t i = 0; i < reverse_node_count; i++) {
        const ReverseNodePatch *patch = &reverse_node_patch[i];
        if (patch->node >= common[O_NODES] ||
            memcmp(owner_row(nodes, patch->node, sizeof(LiveNode)), &patch->before, sizeof(LiveNode))) {
            entry_mismatch++;
            continue;
        }
        unsigned external = 0;
        LiveNode result = patch->after;
        /* Stable name and type-name rows carry a parser namespace token in
           scope. This field is outside the patch when the kind and value are
           unchanged. Keep the receiver's guarded entry value. */
        const bool keep_namespace = result.kind == patch->before.kind &&
                                    (result.kind == NK_NAME || result.kind == NK_TYPE_NAME) &&
                                    result.scope == patch->before.scope;
        if (keep_namespace) result.scope = -1;
        reverse_relocation = (ReverseRelocation){common, s->begin, at, s->end, &external};
        reverse_node_tracing = patch->node;
        result = live_move_node(result, patch->tags);
        reverse_node_tracing = -1;
        reverse_relocation = (ReverseRelocation){0};
        if (keep_namespace) result.scope = patch->before.scope;
        reverse_node_prediction[i] = result;
        external_rows += external != 0;
    }
    reverse_node_compares = !entry_mismatch;
    reverse_node_guarded = reverse_node_compares && !external_rows;
    fprintf(stderr, "LIVE_REVERSE_NODE_PREDICT %s %zu %zu %zu %" PRIu64 "\n",
            reverse_node_guarded ? "ready" : "reject", reverse_node_count,
            entry_mismatch, external_rows, delta_ns() - start);
}

static void reverse_read_patch(OwnerRows nodes) {
    if (!reverse_node_patch) return;
    uint64_t start = delta_ns();
    for (size_t i = 0; i < reverse_node_count; i++) {
        ReverseNodePatch *patch = &reverse_node_patch[i];
        SPARSE_REQUIRE(patch->node < owned->base[O_NODES]);
        memcpy(&patch->before, owner_row(nodes, patch->node, sizeof(LiveNode)), sizeof(LiveNode));
    }
    fprintf(stderr, "LIVE_REVERSE_NODE_ENTRY %zu %" PRIu64 "\n",
            reverse_node_count, delta_ns() - start);
}

static void reverse_publish_patch(OwnerRows nodes) {
    if (!reverse_node_patch) return;
    uint64_t start = delta_ns();
    size_t changed = 0;
    for (size_t i = 0; i < reverse_node_count; i++) {
        ReverseNodePatch *patch = &reverse_node_patch[i];
        memcpy(&patch->after, owner_row(nodes, patch->node, sizeof(LiveNode)), sizeof(LiveNode));
        patch->tags = live_node_tags(&patch->after);
        changed += memcmp(&patch->before, &patch->after, sizeof(LiveNode)) != 0;
    }
    fprintf(stderr, "LIVE_REVERSE_NODE_PUBLISH %zu %zu %" PRIu64 "\n",
            reverse_node_count, changed, delta_ns() - start);
}

static void reverse_verify_patch(OwnerRows nodes) {
    if (!reverse_node_patch || !reverse_node_compares) return;
    size_t equal = 0;
    int64_t first_bad = -1;
    for (size_t i = 0; i < reverse_node_count; i++) {
        const ReverseNodePatch *patch = &reverse_node_patch[i];
        if (!memcmp(owner_row(nodes, patch->node, sizeof(LiveNode)), &reverse_node_prediction[i],
                    sizeof(LiveNode))) equal++;
        else if (first_bad < 0) first_bad = patch->node;
    }
    fprintf(stderr, "LIVE_REVERSE_NODE_ORACLE %zu %zu %" PRId64 "\n",
            reverse_node_count, equal, first_bad);
}''')
replace('''    if (reverse_role() != 1) return;
    const ReverseSlice *sender''',
        '''    int role = reverse_role();
    if (role < 0) return;
    if (role == 0) {
        if (reverse_node_patch) reverse_read_patch(owner_table(p, c, T_P_nodes));
        return;
    }
    const ReverseSlice *sender''')
replace('''    if (ready && type == sender->type)
        reverse_plan_specs(p, c, sender, lengths);''',
        '''    reverse_predict_patch(nodes, sender, lengths, ready && type == sender->type);
    if (ready && type == sender->type)
        reverse_plan_specs(p, c, sender, lengths);''')
replace('''    if (role == 1)
        reverse_verify_specs(checkpoint_program, checkpoint_checker, event);''',
        '''    if (role == 1) {
        reverse_verify_specs(checkpoint_program, checkpoint_checker, event);
        if (reverse_node_patch)
            reverse_verify_patch(owner_table(checkpoint_program, checkpoint_checker, T_P_nodes));
    }''')
replace('''    publish_nodes = old_nodes;
    publish_types = old_types;
    s->used = used;''',
        '''    if (role == 0) reverse_publish_patch(publish_nodes);
    publish_nodes = old_nodes;
    publish_types = old_types;
    s->used = used;''')
replace('''    reverse_slice_enabled = getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''',
        '''    reverse_init_patch();
    reverse_slice_enabled = reverse_node_patch || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''')
args.output.write_text(source)
