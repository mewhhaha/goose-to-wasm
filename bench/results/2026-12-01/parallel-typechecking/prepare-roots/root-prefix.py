#!/usr/bin/env python3
"""Supply a known ordered root prefix in the prepare diagnostic."""
import argparse
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


prefix = []
with gzip.open(args.trace, "rt") as trace:
    for line in trace:
        if not line.startswith("LIVE_PREP_ROOT P 1 write "):
            continue
        row = line.split()
        if row[6] == "-3322":
            prefix.append(int(row[-1]))
assert len(prefix) == len(set(prefix)) == 38

needle = "static void alias_prepare_receipt(void);"
replace(needle, needle + "\nstatic void alias_prepare_symbol_prefix(void);")
needle = "    alias_prepare_receipt();"
replace(needle, needle + "\n    alias_prepare_symbol_prefix();")
needle = "static void prepare_root_after(GRef c, uint64_t start);"
replace(needle, needle + "\nstatic void supply_prepare_symbol_prefix(GRef c, int64_t fn);")
needle = "if (prepare_root_before(g_s9539, g_s9540)) {"
replace(needle, "supply_prepare_symbol_prefix(g_s9539, g_s9540);\n" + needle)
needle = "static bool prepare_root_watching;"
replace(needle, "static const int32_t prefix_roots[] = {" +
        ", ".join(map(str, prefix)) + "};\n" +
        Path(__file__).with_name("root-prefix.c").read_text() + "\n" + needle)
needle = '    const char *root_mode = getenv("GOOSE_NATIVE_PREPARE_ROOT_MODE");'
replace(needle, needle + """
    prepare_symbol_enabled = getenv("GOOSE_NATIVE_PREPARE_ROOT_PREFIX") != NULL;
    if (prepare_symbol_enabled)
        SPARSE_REQUIRE(root_mode && !strcmp(root_mode, "early") &&
                       getenv("GOOSE_NATIVE_PREPARE_DIFFERENCES"));
""")
args.output.write_text(source)
