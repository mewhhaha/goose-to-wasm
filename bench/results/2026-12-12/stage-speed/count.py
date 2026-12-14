"""Count user instructions in a separate serial diagnostic build, never a timed run."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from measure import FLAGS, ROOT, SHA, digest


def wrap(file, name, args):
    src = file.read_text()
    signature = next(line for line in src.splitlines() if line.startswith('fn ' + name + '('))
    code = [f'var count_{name}: i64 = 0;', signature, '    let start = clock_ns();']
    result = ' -> bool' in signature
    code.append('    ' + ('let result = ' if result else '') + f'inner_{name}({args});')
    code.append(f'    count_{name} += clock_ns() - start;')
    if result:
        code.append('    return result;')
    code.extend(['}', signature.replace(name, 'inner_' + name)])
    file.write_text('import os;\n' + src.replace(signature, '\n'.join(code)))


def measure(native, runner, d, tree):
    with tempfile.TemporaryDirectory(dir=d) as td:
        tmp = Path(td)
        for folder in ('stdlib', 'native'):
            shutil.copytree(tree / folder, tmp / folder)
        stage = tmp / 'selfhost'
        stage.mkdir()
        for src in (tree / 'selfhost').glob('*.goose'):
            shutil.copy(src, stage)
        life = stage / 'checker_lifetimes.goose'
        wrap(life, 'life_held_into', 'p, l, owners, holder_type, target, element, slot_safe, use_safe, settled')
        wrap(stage / 'wasm.goose', 'wb_reuse_body',
             'out, locals, code, params, events, body_event_count, prelude_bytes, no_regions, s, fixups')
        driver = stage / 'driver.goose'
        marker = 'let generated = clock_ns();'
        driver.write_text(driver.read_text().replace(marker, marker +
                          ' print(count_life_held_into, " ", count_wb_reuse_body);'))
        guest, output, stats = tmp / 'guest.wasm', tmp / 'out.wasm', tmp / 'stats'
        subprocess.run([native, *FLAGS, '-o', guest], cwd=tmp, check=True)
        cmd = [runner, '--memory-limit-mib', '262144', guest, '--', *FLAGS,
               '--jobs', '1', '--wasm-stats', stats, '-o', output]
        rows = []
        for _ in range(2):
            line = subprocess.check_output(cmd, cwd=d / 'frozen')
            assert digest(output) == SHA
            output.unlink()
            held, reuse = map(int, line.split())
            phases = {k[:-3]: v for k, v in json.loads(stats.read_text()).items() if k.endswith('_ns')}
            rows.append(dict(phases, life_held_into=held, wb_reuse_body=reuse))
        return rows


if __name__ == '__main__':
    native, runner, d = (Path(s).resolve() for s in sys.argv[1:])
    result = {key: measure(native, runner, d, tree)
              for key, tree in [('before', d / 'frozen'), ('after', ROOT)]}
    print(json.dumps(result, indent=2))
