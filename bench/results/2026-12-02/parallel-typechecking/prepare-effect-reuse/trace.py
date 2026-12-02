#!/usr/bin/env python3
"""Trace effect roots and completed return lists for selected sibling receipts."""
from pathlib import Path
import sys


source = Path(sys.argv[1]).read_text()
insertion = 'static void sibling_publish_result(int64_t base, GRef p, GRef c, int64_t fn,\n'
assert source.count(insertion) == 1
source = source.replace(insertion, r'''
static void trace_sibling_roots(GRef p, GRef c, int64_t fn, int64_t route, int64_t result) {
    if (!result || !getenv("GOOSE_DISPATCH_TRACE_EFFECT_ROOTS")) return;
    const OwnerView view = sibling_owner_view(p, c);
    const uint8_t *node = owner_row(view.nodes, fn, 64);
    const int64_t token = cell32(node, 20);
    const OwnerRows heads = owner_table(p, c, T_C_effect_lists), rows = owner_table(p, c, T_C_effects);
    const OwnerRows ret = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows env = owner_table(p, c, T_C_environment_heads);
    const uint8_t *head = fn < heads.len ? owner_row(heads, fn, 20) : NULL;
    const uint8_t *returns = fn < ret.len ? owner_row(ret, fn, 20) : NULL;
    const int64_t count = head ? cell32(head, 16) : 0;
    const int64_t limits = peer_exchange->symbol_limit;
    const int64_t signature = cell32(node, 48);
    fprintf(stderr, "LIVE_EXTENDED_SHAPE %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            route, fn, token, result, count, returns ? (int64_t)cell32(returns, 16) : 0,
            env.len > fn ? cell64(owner_row(env, fn, 8), 0) : -1,
            cell64(node, 8), cell64(owner_row(view.types, signature, 173), 8), limits);
    for (int64_t at = head ? cell64(head, 0) : -1, seen = 0; at >= 0; ++seen) {
        SPARSE_REQUIRE(at < rows.len && seen < rows.len);
        const uint8_t *effect = owner_row(rows, at, 32);
        const int64_t root = cell64(effect, 8);
        const uint8_t *symbol = owner_row(view.symbols, root, 112);
        const int64_t flags = cell64(symbol, 40), owner = cell64(symbol, 56);
        if (!((flags & 2) && root < limits) && !(owner == fn && (flags & 4))) {
            const int64_t owner_token = owner >= 0 && owner < view.nodes.len ?
                cell32(owner_row(view.nodes, owner, 64), 20) : -1;
            const int64_t decl = cell64(symbol, 16);
            const int64_t decl_token = decl >= 0 && decl < view.nodes.len ?
                cell32(owner_row(view.nodes, decl, 64), 20) : -1;
            fprintf(stderr, "LIVE_EXTENDED_EFFECT %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    fn, token, root, cell64(effect, 16), owner, owner_token, decl, decl_token,
                    cell64(symbol, 0), cell64(symbol, 32), cell64(symbol, 8), flags);
        }
        at = cell64(effect, 24);
    }
}

''' + insertion)
old = '    g_fn144222(base, p, c, fn, diagnostics, warnings, route);\n    sibling_shape_node'
new = '''    g_fn144222(base, p, c, fn, diagnostics, warnings, route);
    if (route > 0) trace_sibling_roots(p, c, fn, route, peer_slot(route)->result.reason);
    sibling_shape_node'''
assert source.count(old) == 1
source = source.replace(old, new)
Path(sys.argv[2]).write_text(source)
