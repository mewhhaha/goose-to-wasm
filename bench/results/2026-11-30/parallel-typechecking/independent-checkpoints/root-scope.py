#!/usr/bin/env python3
"""Verify and replay an earlier empty global-root list for duplicate bodies."""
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


replace('static int root_signal[2];', '''static int root_signal[2];
typedef struct {
    int64_t symbol, function;
    int verified;
} RootScope;
static RootScope *root_scopes;
static size_t root_scope_count;
static int32_t saved_root_heads[8];''')
replace('static void transfer_root_input(int64_t tag, int64_t fn) {', '''static void replay_root_scope(int64_t tag, int64_t fn) {
    for (size_t i = 0; i < root_scope_count; ++i) {
        RootScope *scope = &root_scopes[i];
        if (scope->function != fn) continue;
        OwnerRows heads = owner_table(checkpoint_program, checkpoint_checker, T_C_root_symbols);
        int64_t slot = scope->symbol + 9;
        uint8_t *head = slot < heads.len ? (uint8_t *)owner_row(heads, slot, 4) : NULL;
        int32_t current = head ? cell32(head, 0) : -1;
        bool updates_input = fn == root_input->producer && scope->symbol == root_input->symbol;
        if (stream_stage == 0) {
            SPARSE_REQUIRE(updates_input && tag == 2 ? current >= 0 : current == -1);
            if (tag == 2) __atomic_store_n(&scope->verified, 1, __ATOMIC_RELEASE);
        } else if (tag == 1) {
            SPARSE_REQUIRE(__atomic_load_n(&scope->verified, __ATOMIC_ACQUIRE));
            saved_root_heads[i] = current;
            int32_t empty = -1;
            if (head) memcpy(head, &empty, 4);
            fprintf(stderr, "LIVE_ROOT_SCOPE %" PRId64 " %" PRId64 " %d\\n",
                    fn, scope->symbol, current);
        } else {
            if (updates_input) {
                OwnerRows roots = owner_table(checkpoint_program, checkpoint_checker, T_C_roots);
                int32_t rebuilt = current, saved = saved_root_heads[i];
                while (rebuilt >= 0 && saved >= 0) {
                    const uint8_t *a = owner_row(roots, rebuilt, 16);
                    const uint8_t *b = owner_row(roots, saved, 16);
                    SPARSE_REQUIRE(!memcmp(a, b, 12));
                    rebuilt = cell32(a, 12);
                    saved = cell32(b, 12);
                }
                SPARSE_REQUIRE(rebuilt == -1 && saved == -1 && current >= 0);
            } else {
                SPARSE_REQUIRE(current == -1);
            }
            if (head) memcpy(head, &saved_root_heads[i], 4);
        }
    }
}

static void transfer_root_input(int64_t tag, int64_t fn) {
    if (tag <= 2 && root_scope_count) replay_root_scope(tag, fn);''')
replace('''        SPARSE_REQUIRE(pipe(root_signal) == 0);
    }
    SPARSE_REQUIRE(sscanf(option,''', '''        SPARSE_REQUIRE(pipe(root_signal) == 0);
    }
    const char *list = getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_SCOPE");
    if (list) {
        SPARSE_REQUIRE(root_input);
        root_scopes = stream_mapping(sizeof saved_root_heads / sizeof *saved_root_heads * sizeof *root_scopes);
        while (*list) {
            SPARSE_REQUIRE(root_scope_count < sizeof saved_root_heads / sizeof *saved_root_heads);
            RootScope *scope = &root_scopes[root_scope_count++];
            int n = 0;
            SPARSE_REQUIRE(sscanf(list, "%" SCNd64 ":%" SCNd64 "%n",
                                 &scope->symbol, &scope->function, &n) == 2 && n > 0);
            SPARSE_REQUIRE(scope->symbol >= 0 && scope->symbol < owned->base[O_SYMBOLS]);
            list += n;
            SPARSE_REQUIRE(!*list || *list == ',');
            if (*list) ++list;
        }
    }
    SPARSE_REQUIRE(sscanf(option,''')
args.output.write_text(s)
