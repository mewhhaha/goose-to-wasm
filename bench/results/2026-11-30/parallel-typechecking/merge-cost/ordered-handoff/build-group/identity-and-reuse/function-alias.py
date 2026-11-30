#!/usr/bin/env python3
"""Match original function symbols after the containing type and scope IDs are known."""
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


replace('void gt_peer_applied(int64_t route, int64_t count) { peer_slot(route)->applied = count; }',
        '''void gt_peer_applied(int64_t route, int64_t count) {
    PeerSlot *slot = peer_slot(route);
    slot->applied = count;
    fprintf(stderr, "LIVE_CALLEE_REUSE %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
            slot->worker, slot->producer, count, (int64_t)slot->received - (int64_t)slot->published);
}''')
replace('static void live_declaration_aliases(GRef p, GRef c) {',
        'static void live_declaration_aliases(GRef p, GRef c, bool functions) {')
replace('''        if ((kind != 10 && kind != 4 && kind != NK_BINDING) || kind != cell32(prior_node, 16) ||''',
        '''        bool eligible = functions ? kind == 3 : (kind == 10 || kind == 4 || kind == NK_BINDING);
        if (!eligible || kind != cell32(prior_node, 16) ||''')
replace('''        if (!same_declaration(w, o, node)) continue;
        DeclarationScopePair path''',
        '''        if (!same_declaration(w, o, node)) continue;
        if (functions && !known_id_equal(O_SCOPES, cell64(w, 24), cell64(o, 24))) continue;
        DeclarationScopePair path''')
replace('''    fprintf(stderr, "LIVE_DECLARATION_ALIASES %zu %zu\\n", bindings, lexical);
}''',
        '''    fprintf(stderr, "%s %zu %zu\\n", functions ? "LIVE_FUNCTION_ALIASES" : "LIVE_DECLARATION_ALIASES",
            bindings, lexical);
}''')
replace('''    live_declaration_aliases(p, c);
    live_scope_aliases(p, c);
    live_rewrite_aliases(p, c);''',
        '''    live_declaration_aliases(p, c, false);
    live_scope_aliases(p, c);
    live_rewrite_aliases(p, c);
    if (getenv("GOOSE_NATIVE_FUNCTION_DECLARATION_ALIASES"))
        live_declaration_aliases(p, c, true);''')
args.output.write_text(source)
