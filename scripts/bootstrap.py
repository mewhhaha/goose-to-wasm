#!/usr/bin/env python3
"""Build and install the Goose compiler with a C compiler and the frozen seed."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir', type=Path, default=ROOT / 'build')
    parser.add_argument('--source-dir', type=Path, default=ROOT / 'selfhost')
    parser.add_argument('--seed-dir', type=Path, default=ROOT / 'bootstrap')
    parser.add_argument('--stdlib', type=Path, default=ROOT / 'stdlib')
    parser.add_argument('--native-dir', type=Path, default=ROOT / 'native')
    parser.add_argument('--gosling-dir', type=Path, default=ROOT / 'gosling')
    parser.add_argument('--cc', default=os.environ.get('CC', 'clang'))
    parser.add_argument('--optimization', type=int, choices=(0, 1, 2), default=2,
                        help='Goose optimization level for compiler emission (default: 2)')
    parser.add_argument('--verify', action='store_true', help='verify identical self-hosted C output')
    parser.add_argument('--reuse-toolchain', type=Path,
                        help='start from a local verified toolchain.json and verify the new build')
    parser.add_argument('--cache-dir', type=Path,
                        help='reuse native builds and closed seed emissions for identical inputs')
    parser.add_argument('--jobs', type=int, default=1,
                        help='development builds: compile C that marks its units as this many units in '
                             'parallel, without the profile (default: 1, the release build)')
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    evidence = build / 'bootstrap'
    evidence.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='goose-bootstrap-') as directory:
        stage = Path(directory) / 'compiler'
        command = [sys.executable, str(ROOT / 'selfhost/bootstrap.py'),
                   '--seed-dir', str(args.seed_dir.resolve()),
                   '--source-dir', str(args.source_dir.resolve()), '--stdlib', str(args.stdlib.resolve()),
                   '--native-dir', str(args.native_dir.resolve()),
                   '--gosling-dir', str(args.gosling_dir.resolve()),
                   '--output-dir', str(stage), '--cc', args.cc,
                   '--optimization', str(args.optimization)]
        if args.verify:
            command.append('--verify')
        if args.reuse_toolchain:
            command += ['--reuse-toolchain', str(args.reuse_toolchain.resolve())]
        if args.jobs != 1:
            command += ['--jobs', str(args.jobs)]
        if args.cache_dir:
            command += ['--cache-dir', str(args.cache_dir.resolve())]
        result = subprocess.run(command, check=False)
        for path in stage.glob('*'):
            if path.name == 'report.json' or path.suffix in ('.stdout', '.stderr'):
                shutil.copy2(path, evidence / path.name)
        if result.returncode:
            return result.returncode
        report = json.loads((stage / 'report.json').read_text(encoding='utf-8'))
        install = build / 'bin'
        install.mkdir(exist_ok=True)
        exe_name = 'goosew.exe' if (stage / 'goosew.exe').is_file() else 'goosew'
        pending = install / ('.' + exe_name + '.new')
        shutil.copy2(stage / exe_name, pending)
        pending.replace(install / exe_name)
        pending_library = install / '.stdlib.new'
        if pending_library.exists():
            shutil.rmtree(pending_library)
        shutil.copytree(args.stdlib.resolve(), pending_library)
        library = install / 'stdlib'
        if library.exists():
            shutil.rmtree(library)
        pending_library.rename(library)
        metadata = {'schema': 'goose-toolchain-v2', 'implementation': 'goose',
                    'compiler': str(install / exe_name), 'compiler_sha256': report['executable_sha256'],
                    'source_sha256': report['source_sha256'], 'stdlib_sha256': report['stdlib_sha256'],
                    'asset_sha256': report['asset_sha256'],
                    'cc': report['cc'], 'cc_sha256': report['cc_sha256'],
                    'seed_c_sha256': report['seed_c_sha256'],
                    'goose_optimization': report.get('goose_optimization', 0),
                    'executable_c_sha256': report.get('executable_c_sha256', report['seed_c_sha256']),
                    'profile_used': report.get('profile_used', False),
                    'executable_build': report.get('executable_build'),
                    'fixed_point': report.get('fixed_point', False)}
        if 'reused_toolchain' in report:
            metadata['reused_toolchain'] = report['reused_toolchain']
        (build / 'toolchain.json').write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    print(install / exe_name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
