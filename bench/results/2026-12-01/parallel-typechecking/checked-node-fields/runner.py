"""Rotate checked attributes, packed rows, and prior compiler baselines."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(original, replacement):
    global code
    assert code.count(original) == 1, original
    code = code.replace(original, replacement, 1)


replace("p.add_argument('--compare-workers', action='store_true')",
        "p.add_argument('--compare-workers', action='store_true')\n"
        "p.add_argument('--packed-compiler', type=Path)\n"
        "p.add_argument('--columns-compiler', type=Path)\n"
        "p.add_argument('--columns-cold', action='store_true')")
replace("        wide = arm.startswith('wide-')\n        mode = arm.removeprefix('reference-').removeprefix('wide-')",
        "        wide = arm.startswith('wide-')\n"
        "        packed = arm.startswith('packed-')\n"
        "        columns = arm.startswith('columns-')\n"
        "        mode = arm.removeprefix('reference-').removeprefix('wide-').removeprefix('packed-').removeprefix('columns-')")
replace("        if wide:\n            binary = str(args.wide_compiler.resolve())",
        "        if wide:\n            binary = str(args.wide_compiler.resolve())\n"
        "        if packed:\n            binary = str(args.packed_compiler.resolve())\n"
        "        if columns:\n            binary = str(args.columns_compiler.resolve())")
replace("    for index in range(args.rounds if args.only is None else 0):",
        "    if args.packed_compiler or args.columns_compiler:\n"
        "        assert args.compare_node_rows and args.baseline_compiler and not args.affinity_library\n"
        "        modes = ['reference-ordinary', 'reference-install', 'ordinary',\n"
        "                 'install-row-workers', 'install-row-both']\n"
        "        if args.packed_compiler:\n"
        "            modes += ['packed-install-row-workers', 'packed-install-row-both']\n"
        "        if args.columns_compiler:\n"
        "            modes += ['columns-install-row-both']\n"
        "    if args.columns_cold:\n"
        "        assert args.compare_node_rows and args.baseline_compiler\n"
        "        modes = ['reference-ordinary', 'reference-install', 'ordinary',\n"
        "                 'install-row-workers', 'install-row-both']\n"
        "    for index in range(args.rounds if args.only is None else 0):")
replace("    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,",
        "    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,\n"
        "    packed_compiler=util['digest'](args.packed_compiler) if args.packed_compiler else None,\n"
        "    columns_compiler=util['digest'](args.columns_compiler) if args.columns_compiler else None,")
destination.write_text(code)
