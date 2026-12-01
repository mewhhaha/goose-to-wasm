#!/usr/bin/env python3
"""Compare the two workers' state around the same existing checker body."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static bool profile_worker_overlap;',
        '''static bool profile_worker_overlap, reverse_body_trace;''')
replace('''    profile_worker_overlap = getenv("GOOSE_NATIVE_PROFILE_OVERLAP") != NULL;''',
        '''    profile_worker_overlap = getenv("GOOSE_NATIVE_PROFILE_OVERLAP") != NULL;
    reverse_body_trace = getenv("GOOSE_NATIVE_REVERSE_BODY_TRACE") != NULL;''')
replace('''        assert(sent == size);
    }
}

static void owner_lengths''',
        r'''        assert(sent == size);
        if (reverse_body_trace) {
            char counts[1024];
            int n = snprintf(counts, sizeof counts, "LIVE_REVERSE_BODY_SPAN %s %d", role, i);
            for (size_t j = 0; j < O_COUNT; ++j) {
                int wrote = snprintf(counts + n, sizeof counts - (size_t)n, " %" PRId64,
                                     e->end[j] - e->begin[j]);
                assert(wrote > 0 && (size_t)(n + wrote) + 1 < sizeof counts);
                n += wrote;
            }
            counts[n++] = '\n';
            do { sent = write(STDERR_FILENO, counts, (size_t)n); } while (sent < 0 && errno == EINTR);
            assert(sent == n);
        }
    }
}

static void owner_lengths''')
replace('''static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after);
static int native_owner_frame_fast''',
        '''static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after);
static void trace_reverse_body_frame(GRef c, int64_t tag, int64_t fn, const int64_t *lengths);
static int native_owner_frame_fast''')
replace('''    lengths[O_FLOW]++;
    native_owner_event(tag, fn, lengths);''',
        '''    lengths[O_FLOW]++;
    if (reverse_body_trace && stream_stage == 1 && owned_side == WORKER &&
        (tag == 1 || tag == 2) && fn == 446342)
        trace_reverse_body_frame(c, tag, fn, lengths);
    native_owner_event(tag, fn, lengths);''')
replace('static bool prepare_root_watching;',
        r'''static void trace_reverse_root_list(GRef c, int64_t key, int64_t tag) {
    OwnerRows rows = prepare_roots(c);
    int64_t head = prepare_root_head(c, key);
    unsigned count = 0;
    uint64_t hash = UINT64_C(14695981039346656037);
    for (int64_t at = head; at >= 0;) {
        const uint8_t *row = owner_row(rows, at, 16);
        uint32_t root = (uint32_t)cell32(row, 4), kind = (uint32_t)cell32(row, 8);
        hash = (hash ^ root) * UINT64_C(1099511628211);
        hash = (hash ^ kind) * UINT64_C(1099511628211);
        at = cell32(row, 12);
        count++;
        SPARSE_REQUIRE(count <= 4096);
    }
    fprintf(stderr, "LIVE_REVERSE_ROOT_LIST %" PRId64 " %" PRId64 " %" PRId64 " %u %016" PRIx64 "\n",
            stream_target, tag, key, count, hash);
}

static void trace_reverse_body_frame(GRef c, int64_t tag, int64_t fn, const int64_t *lengths) {
    GRef p = checkpoint_program;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    OwnerRows types = owner_table(p, c, T_P_types);
    OwnerRows diagnostics = owner_table(p, c, T_P_diagnostics), warnings = owner_table(p, c, T_P_warnings);
    OwnerRows heads = owner_table(p, c, T_C_effect_lists), returns = owner_table(p, c, T_C_return_root_lists);
    int32_t type = cell32(owner_row(nodes, fn, 64), 48);
    int64_t result = cell64(owner_row(types, type, 173), 8);
    int32_t effects = fn < heads.len ? cell32(owner_row(heads, fn, heads.width), 16) : 0;
    int32_t return_roots = fn < returns.len ? cell32(owner_row(returns, fn, returns.width), 16) : 0;
    fprintf(stderr, "LIVE_REVERSE_FRAME %" PRId64 " %" PRId64 " %" PRId64 " %d %" PRId64
                    " %d %d %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            stream_target, tag, fn, type, result, effects, return_roots, diagnostics.len, warnings.len, delta_ns());

    for (size_t i = 0; i < O_COUNT; i++)
        fprintf(stderr, "LIVE_REVERSE_LENGTH %" PRId64 " %" PRId64 " %zu %" PRId64 "\n",
                stream_target, tag, i, lengths[i]);
    if (tag == 1) {
        trace_reverse_root_list(c, -9286, tag);
        trace_reverse_root_list(c, -4827, tag);
        trace_reverse_root_list(c, -3322, tag);
    }
    if (tag == 2 && effects) {
        OwnerRows list = owner_table(p, c, T_C_effects);
        OwnerRows symbols = owner_table(p, c, T_P_symbols);
        unsigned count = 0;
        for (int64_t at = cell64(owner_row(heads, fn, heads.width), 0); at >= 0;) {
            const uint8_t *row = owner_row(list, at, 32);
            int64_t root = cell64(row, 8);
            const uint8_t *symbol = owner_row(symbols, root, symbols.width);
            fprintf(stderr, "LIVE_REVERSE_EFFECT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    stream_target, root, cell64(row, 16), cell64(symbol, 0), cell64(symbol, 8),
                    cell64(symbol, 32), cell64(symbol, 40), cell64(symbol, 56));
            at = cell64(row, 24);
            SPARSE_REQUIRE(++count <= (unsigned)effects);
        }
        SPARSE_REQUIRE(count == (unsigned)effects);
    }
}

static bool prepare_root_watching;''')
args.output.write_text(source)
