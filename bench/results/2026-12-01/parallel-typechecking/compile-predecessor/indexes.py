#!/usr/bin/env python3
"""Use bounded sparse index tails on the standalone early checker packet."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('''    publish_index_tails = install_mode && getenv("GOOSE_NATIVE_BODY_INDEX_TAILS") &&
                          getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") &&''',
        '''    publish_index_tails = install_mode && getenv("GOOSE_NATIVE_BODY_INDEX_TAILS") &&
                          (compile_predecessor || getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT")) &&''')
replace('''    publish_body_rows = install_mode && getenv("GOOSE_NATIVE_BODY_PUBLICATION") &&
                        getenv("GOOSE_NATIVE_CHECKPOINT_STREAM") &&
                        getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") &&''',
        '''    publish_body_rows = install_mode && getenv("GOOSE_NATIVE_BODY_PUBLICATION") &&
                        (compile_predecessor || (getenv("GOOSE_NATIVE_CHECKPOINT_STREAM") &&
                        getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT"))) &&''')
args.output.write_text(source)
