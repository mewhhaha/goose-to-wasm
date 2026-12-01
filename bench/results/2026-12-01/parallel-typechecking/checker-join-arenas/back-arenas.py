#!/usr/bin/env python3
"""Back all of the hot windows of the frozen three-checkpoint layout."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    update('''    {.table = 55, .slot = 90},  /* Checker.node_nonnegative */
};''', '''    {.table = 55, .slot = 90},  /* Checker.node_nonnegative */
    {.table = 31, .slot = 82},  /* Checker.variables */
    {.table = 34, .slot = 85},  /* Checker.root_nodes */
    {.table = 49, .slot = 94},  /* Checker.reparse_body_tok */
    {.table = 57, .slot = 108}, /* Checker.return_root_lists */
    {.table = 59, .slot = 110}, /* Checker.specialization_rows */
};''')
    update('if (!b->watch || !a->region || !a->region->base) continue;',
           'if (!a->len || !a->region || !a->region->base) continue;')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
