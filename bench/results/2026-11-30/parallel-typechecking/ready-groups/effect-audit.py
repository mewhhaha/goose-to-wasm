#!/usr/bin/env python3
"""Describe the typed effect differences after semantic ID relocation."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
s = args.source.read_text()

mark = 'static void state_verify(GRef p, GRef c) {'
assert s.count(mark) == 1
s = s.replace(mark, Path(__file__).with_name('effect-audit.c').read_text() + '\n' + mark, 1)
mark = '        OwnerRows serial = owner_table(p, c, table);\n        if (trial.len != serial.len'
assert s.count(mark) == 1
s = s.replace(mark, '''        OwnerRows serial = owner_table(p, c, table);
        if (table == T_C_effects) audit_effects(trial, serial);
        if (trial.len != serial.len''', 1)
args.output.write_text(s)
