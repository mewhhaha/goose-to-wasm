#!/usr/bin/env python3
"""Record inherited reads caused by the configured write-tracking granule."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('    if (worker_access_probe) native_granule = 1;\n', '')
replace('''            worker_access[i][index] |= 2;
            if (mprotect((void *)page, native_page, PROT_READ) != 0) _exit(80);''',
        '''            worker_access[i][index] |= 2;''')
replace('''        /* Capture neighboring pages while they are still read-only. */
        memcpy(sparse_saved''', '''        if (worker_access_probe) {
            for (size_t j = first; j < limit; ++j) worker_access[i][j] |= 1;
            if (mprotect((void *)address, bytes, PROT_READ) != 0) _exit(80);
        }
        /* Capture neighboring pages while they are still read-only. */
        memcpy(sparse_saved''')
args.output.write_text(source)
