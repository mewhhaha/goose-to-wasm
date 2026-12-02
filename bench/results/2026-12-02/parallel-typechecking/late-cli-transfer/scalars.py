#!/usr/bin/env python3
"""Capture compiler scalar fields around the CLI boundary."""
import argparse
from pathlib import Path
import re


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


names = {(side, field): name for side, field, name in re.findall(
    r'REPORT\(([pc]), (f\d+), "(?:Checker|Program)\.(\w+)"\);', source)}
lines = []
for side, typename in (("p", "g_t29"), ("c", "g_t180")):
    definition, = re.findall(r"^typedef struct \{([^{}]+)\} " + typename + r";$", source, re.MULTILINE)
    for field_type, field in re.findall(r"(g_t\d+) (f\d+);", definition):
        if field_type not in ("g_t1", "g_t5"):
            continue
        name = f"{side}.{names[side, field]}"
        lines.append(f'    fprintf(out, "{name} %" PRId64 "\\n", (int64_t){side}->{field});')
replace(
    "static void cli_export_begin(GRef p, GRef c) {",
    r'''static void cli_export_scalars(GRef program, GRef checker, const char *part) {
    const char *path = combined_first_getenv("GOOSE_CLI_EXPORT");
    FILE *out = cli_export_file(path, part);
    const DeltaProgram *p = (const DeltaProgram *)g_address(program);
    const DeltaChecker *c = (const DeltaChecker *)g_address(checker);
''' + "\n".join(lines) + r'''
    SPARSE_REQUIRE(fclose(out) == 0);
}

static void cli_export_begin(GRef p, GRef c) {''',
)
replace('    cli_export_context(c, "entry");',
        '    cli_export_context(c, "entry");\n    cli_export_scalars(p, c, "entry");')
replace('    cli_export_context(c, "exit");',
        '    cli_export_context(c, "exit");\n    cli_export_scalars(p, c, "exit");')
args.output.write_text(source)
