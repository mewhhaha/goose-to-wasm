"""Reproduce the portable compiler's equal-share failure and profile-guided sweep."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from compare import BASE, ROOT, FLAGS, WIDE, WASM, digest


def main():
    compiler = Path(sys.argv[1]).resolve()
    data = dict(source=BASE, compiler=digest(compiler), node=sp.check_output(['node', '-v'], text=True).strip(),
                wasmtime=sp.check_output([sys.executable, '-c', 'from importlib.metadata import version;print(version("wasmtime"))'],
                                         text=True).strip(), runs=[])
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with sp.Popen(['git', 'archive', BASE, 'selfhost/*.goose', 'native', 'stdlib'],
                      cwd=ROOT, stdout=sp.PIPE) as archive:
            sp.run(['tar', 'xf', '-', '-C', work], stdin=archive.stdout, check=True)
        assert not archive.returncode
        profile = work / 'regions'
        env = dict(os.environ, GOOSEW_DAEMON='0', GOOSE_REGION_STATS='1')
        env.pop('GOOSE_REGION_PROFILE', None)
        for pages, mode in [(262144, 'equal'), (4194304, 'train'), (65536, 'profile'),
                            (32768, 'profile'), (16384, 'profile')]:
            flags = ['--wasm-region-profile', profile] if mode == 'profile' else []
            sp.run([compiler, *FLAGS, '--jobs', '1', '-O2', '--wasm-memory64', '--wasm-max-pages', str(pages),
                    '--wasm-region-stats', *flags, '-o', 'probe.wasm'], cwd=work, env=env, check=True)
            engine = ['node', ROOT / 'scripts/run_wasm.mjs']
            run_env = env.copy()
            if mode == 'train':
                engine = [sys.executable, ROOT / 'scripts/run_wasmtime.py']
                run_env['GOOSE_REGION_PROFILE'] = str(profile)
            (work / 'out.wasm').unlink(missing_ok=True)
            proc = sp.run([*engine, 'probe.wasm', '--', *FLAGS, *WIDE], cwd=work, env=run_env,
                          capture_output=True, text=True)
            output = None if proc.returncode else digest(work / 'out.wasm')
            if mode == 'equal':
                assert 'data region exhausted' in proc.stderr, proc.stderr
            else:
                assert output == WASM, proc.stderr
            data['runs'].append(dict(mode=mode, pages=pages, exit=proc.returncode, output=output,
                                     stats=proc.stderr.strip()))
        data['profile'] = digest(profile)
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
