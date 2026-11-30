#!/usr/bin/env python3
"""Enable coordinator phase measurements and the controlled merge variants."""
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


replace('args = p.parse_args()', """p.add_argument('--profile-parts', action='store_true')
p.add_argument('--serial-spans', action='store_true')
p.add_argument('--prelude', action='store_true')
p.add_argument('--compare-prelude', action='store_true')
p.add_argument('--spec-prefix', action='store_true')
p.add_argument('--compare-spec-prefix', action='store_true')
p.add_argument('--ordered-prelude')
p.add_argument('--compare-ordered-prelude', action='store_true')
p.add_argument('--parallel-apply', action='store_true')
p.add_argument('--compare-parallel-apply', action='store_true')
p.add_argument('--write-inventory', action='store_true')
p.add_argument('--prefault-plan', type=Path)
p.add_argument('--compare-prefault', action='store_true')
p.add_argument('--split-apply', action='store_true')
p.add_argument('--compare-split-apply', action='store_true')
p.add_argument('--data-pages', action='store_true')
p.add_argument('--collapse-pages', action='store_true')
p.add_argument('--compare-collapse', action='store_true')
p.add_argument('--async-collapse', action='store_true')
p.add_argument('--compare-async-collapse', action='store_true')
args = p.parse_args()""")
replace("        if regular != 'ordinary':", """        if args.data_pages:
            e['GOOSE_NATIVE_DATA_PAGES'] = '1'
            if regular == 'ordinary':
                e.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=f'{launch}:1038347:1037136',
                         GOOSE_NATIVE_CHECKPOINT_SPAN='serial')
        if args.serial_spans and regular == 'ordinary':
            e.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=f'{launch}:1038202:1028193',
                     GOOSE_NATIVE_CHECKPOINT_SPAN='serial')
        if regular != 'ordinary':""")
replace("            if dual:\n                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'", """            if args.profile_parts:
                e['GOOSE_NATIVE_MERGE_PROFILE'] = '1'
            if dual:
                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'""")
replace("        dual = args.dual or name.endswith('-dual')", """        async_collapse = args.async_collapse or name.endswith('-async')
        name = name.removesuffix('-async')
        collapse = args.collapse_pages or name.endswith('-huge')
        name = name.removesuffix('-huge')
        split_apply = args.split_apply or name.endswith('-split')
        name = name.removesuffix('-split')
        populate = name.endswith('-pages') or (args.prefault_plan and not args.compare_prefault)
        name = name.removesuffix('-pages')
        parallel_apply = args.parallel_apply or name.endswith('-apply')
        name = name.removesuffix('-apply')
        local_prelude = name.endswith('-ordered') or (args.ordered_prelude and not args.compare_ordered_prelude)
        name = name.removesuffix('-ordered')
        spec_prefix = args.spec_prefix or name.endswith('-spec')
        name = name.removesuffix('-spec')
        prelude = args.prelude or local_prelude or name.endswith('-prelude')
        name = name.removesuffix('-prelude')
        dual = args.dual or prelude or name.endswith('-dual')""")
replace("                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'", """                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'
            if parallel_apply or split_apply:
                e['GOOSE_NATIVE_PARALLEL_APPLY'] = '1'
            if split_apply:
                e['GOOSE_NATIVE_SPLIT_APPLY'] = '1'
            if collapse or async_collapse:
                e['GOOSE_NATIVE_LIFETIME_HUGE'] = 'async' if async_collapse else 'sync'
            if populate:
                e['GOOSE_NATIVE_PREFAULT_PLAN'] = str(args.prefault_plan.resolve())
            if args.write_inventory:
                e['GOOSE_NATIVE_WRITE_INVENTORY'] = '1'
            if spec_prefix:
                e['GOOSE_NATIVE_SPEC_OWNER_PREFIX'] = '1'
            if prelude:
                e['GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY'] = '1'
                e['GOOSE_NATIVE_STATE'] = 'install' if regular == 'install' else 'trial'
            if local_prelude:
                e['GOOSE_NATIVE_CHECKPOINT_ORDERED_PRELUDE'] = args.ordered_prelude""")
replace("if dual and args.root_input:", "if dual and args.root_input and not local_prelude:")
replace("if dual and args.root_scope:", "if dual and args.root_scope and not local_prelude:")
replace("        success = (proc.returncode", """        if prelude and regular != 'ordinary':
            wanted = [(1, 1037136, int(regular == 'install'))]
        success = (proc.returncode""")
replace("    modes.extend(", """    if args.compare_spec_prefix:
        modes.append('install-dual-spec')
    if args.compare_prelude:
        modes.append('install-dual-prelude')
    if args.compare_ordered_prelude:
        modes.append('install-dual-ordered')
    if args.compare_parallel_apply:
        modes.append('install-dual-apply')
    if args.compare_prefault:
        modes.append('install-dual-pages')
    if args.compare_split_apply:
        modes.append('install-dual-split')
    if args.compare_collapse:
        modes.append('install-dual-huge')
    if args.compare_async_collapse:
        modes.append('install-dual-async')
    modes.extend(""")
replace("            run('audit-second-dual', 8, 'wasm', -1)", """            run('audit-second-dual', 8, 'wasm', -1)
        if args.compare_spec_prefix:
            run('trial-dual-spec', 8, 'wasm', -1)
            run('audit-second-dual-spec', 8, 'wasm', -1)
        if args.compare_prelude:
            run('audit-second-dual-prelude', 8, 'wasm', -1)
        if args.compare_ordered_prelude:
            run('audit-second-dual-ordered', 8, 'wasm', -1)
        if args.compare_parallel_apply:
            run('audit-second-dual-apply', 8, 'wasm', -1)
        if args.compare_prefault:
            run('audit-second-dual-pages', 8, 'wasm', -1)
        if args.compare_split_apply:
            run('audit-second-dual-split', 8, 'wasm', -1)
        if args.compare_collapse:
            run('audit-second-dual-huge', 8, 'wasm', -1)
        if args.compare_async_collapse:
            run('audit-second-dual-async', 8, 'wasm', -1)""")
args.output.write_text(s)
