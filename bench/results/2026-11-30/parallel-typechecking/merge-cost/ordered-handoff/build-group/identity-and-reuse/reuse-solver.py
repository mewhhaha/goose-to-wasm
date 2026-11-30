#!/usr/bin/env python3
"""Allow the ordered worker to request an already checked callee in the diagnostic build."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('''                   !getenv("GOOSE_LEASE_EXCHANGE") && !getenv("GOOSE_OWNER_TRACE") &&''',
        '''                   (!peer_exchange || (prelude_only && ordered_prelude_count && !early_frontend &&
                                       !root_input && peer_at_demand && !peer_exchange->audit)) &&
                   !getenv("GOOSE_OWNER_TRACE") &&''')
replace('''    if (candidate) report_binding_symbol("worker", candidate);

    OwnerRows tokens''', '''    if (candidate) report_binding_symbol("worker", candidate);
    if (candidate && prior >= 0 && prior < symbols.len) {
        const uint8_t *ordered = owner_row(symbols, prior, 112);
        int64_t type_w = cell64(candidate, 8), type_p = cell64(ordered, 8);
        int64_t scope_w = cell64(candidate, 24), scope_p = cell64(ordered, 24);
        fprintf(stderr, "LIVE_BINDING_IDS %" PRId64 " %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                type_w, live_node_id(O_TYPES, type_w), type_p,
                scope_w, live_node_id(O_SCOPES, scope_w), scope_p);
        LiveAppends work_types = live_appends(T_P_types);
        OwnerRows ordered_types = owner_table(state.p, state.c, T_P_types);
        if (type_w >= work_types.first && type_w < work_types.len &&
            type_p >= 0 && type_p < ordered_types.len) {
            const uint8_t *a = live_append(work_types, type_w);
            const uint8_t *b = owner_row(ordered_types, type_p, 173);
            fputs("LIVE_BINDING_TYPES", stderr);
            for (size_t field = 0; field < 144; field += 8)
                fprintf(stderr, " %zu:%" PRId64 ":%" PRId64, field, cell64(a, field), cell64(b, field));
            fputc('\\n', stderr);
        }
    }

    OwnerRows tokens''')
args.output.write_text(source)
