"""Measure asynchronous input and destination preparation at two Blot2 joins."""
from pathlib import Path
import sys

source, output = map(Path, sys.argv[1:])
code = source.read_text()


def replace(original, replacement):
    global code
    assert code.count(original) == 1, original
    code = code.replace(original, replacement, 1)


replace("p.add_argument('--stream-plan', type=Path)", """p.add_argument('--stream-plan', type=Path)
p.add_argument('--adoption', choices=('input', 'output', 'both'))
p.add_argument('--two-join-plan', action='store_true')
p.add_argument('--compare-adoption', action='append',
               choices=('input', 'output', 'both', 'maps', 'combined', 'pipeline'), default=[])
p.add_argument('--baseline-compiler', type=Path)
p.add_argument('--confirm-adoption', action='store_true')""")
replace("'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}",
        "'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_', 'GOOSE_EARLY_ADOPTION'))}")
replace("    def run(mode, jobs, kind, index):\n        e = env.copy()", """    def run(arm, jobs, kind, index):
        reference = arm.startswith('reference-')
        mode = arm.removeprefix('reference-')
        e = env.copy()""")
replace("        if mode != 'ordinary' and join_variant:", """        adoption = args.adoption
        two_maps = args.two_join_plan
        if mode.startswith('adopt-'):
            selected = mode.removeprefix('adopt-')
            two_maps = selected in ('maps', 'combined', 'pipeline')
            if selected in ('combined', 'pipeline'):
                adoption = 'both'
            else:
                adoption = None if selected == 'maps' else selected
            configured_mode = 'install'
        if mode != 'ordinary' and not reference:
            if adoption:
                assert args.dual and args.payload_first_root
                e['GOOSE_EARLY_ADOPTION'] = adoption
            if two_maps:
                assert args.dual and args.payload_first_root
                e.update(GOOSE_NATIVE_JOIN_PLAN='all', GOOSE_NATIVE_WORKER_CHOICES='1')
        if mode != 'ordinary' and join_variant:""")
replace("        asynchronous = args.async_snapshot or mode.startswith('install-async-')",
        "        asynchronous = args.async_snapshot or mode.startswith('install-async-') or mode == 'adopt-pipeline'")
replace("        release = args.async_release or mode.startswith('install-async-release')",
        "        release = args.async_release or mode.startswith('install-async-release') or mode == 'adopt-pipeline'")
replace("        cmd = ['timeout', '75', *options, '--jobs', str(jobs)]",
        "        binary = str(args.baseline_compiler.resolve()) if reference else options[0]\n"
        "        cmd = ['timeout', '75', binary, *options[1:], '--jobs', str(jobs)]")
replace("        row = dict(arm=mode,", "        row = dict(arm=arm,")
replace("        trace.write(f'RUN {mode}", "        trace.write(f'RUN {arm}")
replace("        print(mode, jobs, kind, index,", "        print(arm, jobs, kind, index,")
replace("    for index in range(args.rounds if args.only is None else 0):", """    if args.compare_adoption:
        assert args.no_proof and not args.only and not args.adoption and not args.two_join_plan
        modes = ['ordinary', 'install', *('adopt-' + arm for arm in args.compare_adoption)]
    if args.baseline_compiler:
        assert args.compare_adoption and not args.affinity_library
        modes = ['reference-ordinary', *modes, 'reference-install']
    if args.confirm_adoption:
        assert args.baseline_compiler and len(args.compare_adoption) == 1
        modes = ['reference-ordinary', 'ordinary', 'adopt-' + args.compare_adoption[0]]
    for index in range(args.rounds if args.only is None else 0):""")
replace("    compiler=util['digest'](args.compiler), options=options, launch=args.launch,",
        "    compiler=util['digest'](args.compiler),\n"
        "    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,\n"
        "    options=options, launch=args.launch,")
output.write_text(code)
