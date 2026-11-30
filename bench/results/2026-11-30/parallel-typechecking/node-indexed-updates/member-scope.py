#!/usr/bin/env python3
"""Preserve the parser's namespace token on a lowered member-call name."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('    TAG_TYPE_AUX = 4,', '    TAG_TYPE_AUX = 4,\n    TAG_MEMBER_NAMESPACE = 8,')
replace('''        tag |= TAG_QUALIFIER;
    if (n->kind == NK_UNARY''', '''        tag |= TAG_QUALIFIER;
    // check_call lowers a member to a synthetic name and copies its parser
    // namespace token. The callee still has no checked expression type.
    if (n->kind == NK_NAME && n->aux == 1 && n->flags == 0 &&
        n->type < 0 && n->scope >= 0)
        tag |= TAG_MEMBER_NAMESPACE;
    if (n->kind == NK_UNARY''')
replace('''    row.scope = (int32_t)live_node_id(O_SCOPES, row.scope);''', '''    row.scope = (int32_t)live_node_id(tags & TAG_MEMBER_NAMESPACE ? O_TOKENS : O_SCOPES,
                                     row.scope);''')
replace('''                if (!same_rewrite(w, o, tags[local - worker.first])) continue;
                DeclarationScopePair scopes_path[64];
                size_t count = 0;
                if (!lexical_scope_path(worker_scopes, scopes, scopes_used,
                                        cell32(w, 56), cell32(o, 56), scopes_path, &count))
                    continue;''', '''                uint8_t tag = tags[local - worker.first];
                if (!same_rewrite(w, o, tag)) continue;
                DeclarationScopePair scopes_path[64];
                size_t count = 0;
                int32_t worker_scope = cell32(w, 56), prior_scope = cell32(o, 56);
                if (tag & TAG_MEMBER_NAMESPACE) {
                    if (!known_id_equal(O_TOKENS, worker_scope, prior_scope)) continue;
                } else if (!lexical_scope_path(worker_scopes, scopes, scopes_used,
                                               worker_scope, prior_scope, scopes_path, &count)) {
                    continue;
                }''')
args.output.write_text(source)
