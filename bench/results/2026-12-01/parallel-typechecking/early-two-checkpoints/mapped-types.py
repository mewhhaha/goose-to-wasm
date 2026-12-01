#!/usr/bin/env python3
"""Match mapped type declarations with the same lexical and type identities."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '''        int32_t kind = cell32(wn, 16);
        if ((kind != 10 && kind != 4 && kind != NK_BINDING) ||
            canonical < sm->first'''
replacement = '''        int32_t kind = cell32(wn, 16);
        const bool type_declaration = getenv("GOOSE_NATIVE_EARLY_TYPE_DECLARATIONS") &&
                                      cell64(worker, 40) == 16 && cell64(worker, 32) < 0;
        if ((kind != 10 && kind != 4 && kind != NK_BINDING && !type_declaration) ||
            canonical < sm->first'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
