#!/usr/bin/env python3
"""Use the recorded read ranges for dual workers and guard whole write granules."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """        for (size_t j=first; j<limit; ++j) if (table->pages[j]) _exit(79);
        uintptr_t address = table->first + first * native_page;""",
    """        for (size_t j = first; j < limit; ++j) {
            if (replica->hidden && j < replica->pages && !replica->keep[j]) _exit(96);
            if (table->pages[j]) _exit(79);
        }
        uintptr_t address = table->first + first * native_page;""",
)
replace(
    """            a &= ~(native_granule - 1);
            b = (b + native_granule - 1) & ~(native_granule - 1);
            if (b > current->pages) b = current->pages;
            memset(current->keep + a, 1, b - a);""",
    """            if (!dual_snapshot) {
                a &= ~(native_granule - 1);
                b = (b + native_granule - 1) & ~(native_granule - 1);
                if (b > current->pages) b = current->pages;
            }
            memset(current->keep + a, 1, b - a);""",
)
args.output.write_text(source)
