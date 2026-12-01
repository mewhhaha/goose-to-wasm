"""Compare the ordered installer, inline lookup, and append blocks."""
from pathlib import Path
import sys

source, output = map(Path, sys.argv[1:])
code = source.read_text()


def replace(original, replacement):
    global code
    assert code.count(original) == 1, original
    code = code.replace(original, replacement, 1)


replace("p.add_argument('--confirm-adoption', action='store_true')",
        "p.add_argument('--confirm-adoption', action='store_true')\n"
        "p.add_argument('--previous-installer', type=Path)\n"
        "p.add_argument('--inline-installer', type=Path)")
replace("        mode = arm.removeprefix('reference-')",
        "        previous = arm == 'previous-combined'\n"
        "        inline = arm == 'inline-combined'\n"
        "        mode = 'adopt-combined' if previous or inline else arm.removeprefix('reference-')")
replace("        binary = str(args.baseline_compiler.resolve()) if reference else options[0]",
        "        binary = str(args.baseline_compiler.resolve()) if reference else options[0]\n"
        "        if previous:\n"
        "            binary = str(args.previous_installer.resolve())\n"
        "        if inline:\n"
        "            binary = str(args.inline_installer.resolve())")
replace("    for index in range(args.rounds if args.only is None else 0):",
        "    if args.previous_installer:\n"
        "        assert args.baseline_compiler and not args.only and args.no_proof\n"
        "        modes = ['reference-ordinary', 'ordinary', 'previous-combined', 'adopt-combined']\n"
        "        if args.inline_installer:\n"
        "            modes.insert(-1, 'inline-combined')\n"
        "    for index in range(args.rounds if args.only is None else 0):")
replace("    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,",
        "    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,\n"
        "    previous=util['digest'](args.previous_installer) if args.previous_installer else None,\n"
        "    inline=util['digest'](args.inline_installer) if args.inline_installer else None,")
output.write_text(code)
