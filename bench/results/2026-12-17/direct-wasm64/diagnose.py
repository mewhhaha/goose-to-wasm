"""Count instructions at three driver stops, with release and control binaries."""
import argparse
from pathlib import Path
import tempfile
import json

from baseline import COMPILERS, FLAGS, MODULES, SOURCE, VERSIONS, build, digest, measure, prepare


def run(root, output):
    rows = []
    tools = {}
    for version in VERSIONS[1:]:
        folder = root / version[-1]
        tools[version] = {}
        for binary, profile in [('goosew', 'profile.profdata'), ('plain', None),
                                ('serial', 'training/bootstrap/profile.profdata'),
                                ('atomic', 'atomic-training/bootstrap/profile.profdata')]:
            exe = folder / binary
            info = dict(sha256=digest(exe))
            if binary == 'goosew' and info['sha256'] != COMPILERS[version]:
                raise ValueError(f'Unexpected release binary for {version}')
            if profile:
                info['profile_sha256'] = digest(folder / profile)
            tools[version][binary] = info
    for jobs in ['auto', '1']:
        for stage in ['parse', 'check', 'direct']:
            for binary in ['goosew', 'plain', 'serial', 'atomic']:
                for i in range(3):
                    for version in VERSIONS[1:][::1 if i % 2 == 0 else -1]:
                        exe = root / version[-1] / binary
                        if stage == 'direct':
                            result = measure(exe, MODULES[version], [*FLAGS[:-1], jobs])
                        else:
                            result = build([exe, *FLAGS[:7], '--jobs', jobs, '--' + stage])
                        rows.append(dict(version=version, binary=binary, jobs=jobs, stage=stage,
                                         trial=i+1, instructions=result['instructions']))
                print(jobs, stage, binary, [x['instructions'] for x in rows[-6:]], flush=True)
    output.write_text(json.dumps(dict(source=SOURCE, tools=tools, trials=rows), indent=1) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='parent directory of the 5/ and 6/ build folders')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        prepare(tmp)
        run(root, output)
