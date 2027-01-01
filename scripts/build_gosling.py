#!/usr/bin/env python3
"""Build gosling, the second compiler, beside an installed goosew."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--goosew', type=Path, default=None, help='the compiler that compiles it (default: the one in build/bin)')
    parser.add_argument('--cc', default=os.environ.get('CC', 'clang'))
    parser.add_argument('--output', type=Path, default=None, help='default: gosling beside goosew')
    args = parser.parse_args()
    suffix = '.exe' if sys.platform == 'win32' else ''
    goosew = (args.goosew or ROOT / 'build/bin' / ('goosew' + suffix)).resolve()
    output = (args.output or goosew.with_name('gosling' + suffix)).resolve()
    source = ROOT / 'gosling'
    with tempfile.TemporaryDirectory(prefix='gosling-') as directory:
        work = Path(directory)
        subprocess.run([goosew, source / 'main.goose', '--stdlib', ROOT / 'stdlib', '--no-daemon', '--compiler', 'classic',
                        '--target', 'c', '--standalone', '-O2', '-o', work / 'gosling.c'], check=True)
        shutil.copyfile(source / 'native.c', work / 'native.c')
        libraries = ['-lm'] if sys.platform == 'win32' else ['-lm', '-lpthread'] if sys.platform == 'darwin' else ['-lm', '-ldl', '-pthread']
        subprocess.run([args.cc, '-std=gnu11', '-O2', '-w', 'gosling.c', 'native.c', *libraries, '-o', 'gosling' + suffix], cwd=work, check=True)
        pending = output.with_name('.gosling.new' + suffix)
        shutil.copy2(work / ('gosling' + suffix), pending)
        pending.replace(output)
    print(output)


if __name__ == '__main__':
    main()
