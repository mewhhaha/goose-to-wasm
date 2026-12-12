"""Instrument a disposable source copy for the experimental instruction counter host."""
import sys
from pathlib import Path

life = Path(sys.argv[1]) / 'selfhost/checker_lifetimes.goose'
src = 'import os;\n' + life.read_text()
a = src.index('fn life_check_attempt(')
body = src[a:]
body = body.replace('        l.pass += 1;', '        l.pass += 1; let started = clock_ns();', 1)
mark = '        var settled = l.revision == before;'
body = body.replace(mark, '        print("pass ", l.pass, " ", clock_ns() - started);\n' + mark, 1)
src = src[:a] + body
if 'fn life_run_ops(' in src:
    src += '\nvar op_runs: i64 = 0; var op_build: i64 = 0;\n'
    src = src.replace('    var pc = life_i32map_get(l.op_keys', '    op_runs++; var pc = life_i32map_get(l.op_keys')
    src = src.replace('        pc = l.ops.len;', '        let t = clock_ns(); pc = l.ops.len;')
    end = 'life_i32map_set(l.op_keys, l.op_starts, l.op_count, blk, pc);'
    src = src.replace(end, end + ' op_build += clock_ns() - t;')
    src = src.replace('        life_export_provenance(p, l);',
        '        print("blocks ", l.op_count, " ops ", l.ops.len, " runs ", op_runs, " build ", op_build);\n'
        '        life_export_provenance(p, l);')
life.write_text(src)
