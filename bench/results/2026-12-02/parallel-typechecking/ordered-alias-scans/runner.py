#!/usr/bin/env python3
"""Compare packet field filtering and early scope publication."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    "p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))",
    """p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))
p.add_argument('--compare-lazy-aliases', action='store_true')
p.add_argument('--profile-map-census', action='store_true')
p.add_argument('--compare-first-scope', choices=('screen', 'both'))
p.add_argument('--compare-join-writers', choices=('screen', 'cold', 'scope', 'facts', 'writers'))""",
)
replace(
    """                 'install-explain-prefix-private-huge': 'prefix'}.get(mode)""",
    """                 'install-explain-prefix-private-huge': 'prefix',
                 'install-explain-prefix-private-huge-lazy': 'prefix',
                 'install-explain-prefix-private-huge-scope': 'prefix',
                 'install-explain-prefix-private-huge-both': 'prefix',
                 'install-explain-prefix-private-huge-facts': 'prefix',
                 'install-explain-prefix-private-huge-writers': 'prefix',
                 'install-explain-prefix-private-huge-all': 'prefix'}.get(mode)""",
)
replace(
    """        e = env.copy()
        if args.compare_join_ahead:""",
    """        e = env.copy()
        if args.profile_map_census and mode != 'ordinary':
            e.update(GOOSE_NATIVE_MAP_CENSUS='1', GOOSE_FIRST_NATIVE_MAP_CENSUS='1')
        if args.compare_lazy_aliases or args.compare_first_scope or args.compare_join_writers:
            for flag in ('GOOSE_NATIVE_LAZY_ALIAS_SCAN', 'GOOSE_FIRST_NATIVE_LAZY_ALIAS_SCAN'):
                e.pop(flag, None)
                if arm.endswith(('-huge-lazy', '-huge-both', '-huge-all')):
                    e[flag] = '1'
            for flag in ('GOOSE_FIRST_JOIN_SCOPE_WRITER', 'GOOSE_FIRST_JOIN_STABLE_SCOPE_NAMES'):
                e.pop(flag, None)
                if arm.endswith(('-huge-scope', '-huge-both', '-huge-writers', '-huge-all')):
                    e[flag] = '1'
            for flag in ('GOOSE_JOIN_FACTS_WRITER', 'GOOSE_FIRST_JOIN_FACTS_WRITER'):
                e.pop(flag, None)
                if arm.endswith(('-huge-facts', '-huge-writers', '-huge-all')):
                    e[flag] = '1'
        if args.compare_join_ahead:""",
)
replace(
    """            'install-explain-prefix-private-huge': 'huge',
        }""",
    """            'install-explain-prefix-private-huge': 'huge',
            'install-explain-prefix-private-huge-lazy': 'huge',
            'install-explain-prefix-private-huge-scope': 'huge',
            'install-explain-prefix-private-huge-both': 'huge',
            'install-explain-prefix-private-huge-facts': 'huge',
            'install-explain-prefix-private-huge-writers': 'huge',
            'install-explain-prefix-private-huge-all': 'huge',
        }""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_lazy_aliases:
        assert args.compare_node_image == 'huge'
        modes = ['ordinary', 'install-explain-prefix-private-huge',
                 'install-explain-prefix-private-huge-lazy']
    if args.compare_first_scope:
        assert args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        modes = ['ordinary', private, private + '-both']
        if args.compare_first_scope == 'screen':
            modes[2:2] = [private + '-lazy', private + '-scope']
    if args.compare_join_writers:
        assert args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        choices = {
            'screen': ('lazy', 'scope', 'facts', 'all'),
            'cold': ('scope', 'facts', 'writers'),
        }.get(args.compare_join_writers, (args.compare_join_writers,))
        modes = ['ordinary', private, *(private + '-' + choice for choice in choices)]
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
