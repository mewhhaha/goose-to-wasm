#!/usr/bin/env python3
"""Exercise end-to-end output independently of the table audit."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace("p.add_argument('--only')",
        """p.add_argument('--only')
p.add_argument('--install', action='store_true')
p.add_argument('--ir', action='store_true')""")
replace("                    GOOSE_NATIVE_NODE_MERGE='1', GOOSE_NATIVE_STATE='trial',",
        """                    GOOSE_NATIVE_NODE_MERGE='1',
                     GOOSE_NATIVE_STATE='install' if args.install else 'trial',""")
replace("""            run = subprocess.run([*common, '-o', wasm], stderr=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, env=e)""",
        """            command = common + (['--dump-ir'] if args.ir else ['-o', wasm])
            with (wasm.open('wb') if args.ir else open(os.devnull, 'wb')) as stdout:
                run = subprocess.run(command, stderr=subprocess.PIPE, stdout=stdout, env=e)""")
replace("""                result.update(wasm=util['digest'](wasm), warnings=warnings)""",
        """                digest = util['digest'](wasm)
                expected = util['EXPECTED']['ir' if args.ir else 'wasm']
                result.update(digest=digest, expected=expected, output_matches=digest == expected,
                              warnings=warnings, warning_matches=warnings == util['EXPECTED']['warnings'])""")
replace("dict(compiler=util['digest'](args.compiler), rows=rows)",
        """dict(compiler=util['digest'](args.compiler), mode='install' if args.install else 'trial',
                                  ir=args.ir, rows=rows)""")
args.output.write_text(s)
