"""Instrument a disposable source tree. Run only on serial inputs."""
from pathlib import Path
import sys
life = Path(sys.argv[1]) / 'selfhost/checker_lifetimes.goose'
src = 'import os;\n' + life.read_text()
def insert(start, anchor, code):
    global src
    pos = src.index(anchor, src.index(start))
    src = src[:pos] + code + '\n    ' + src[pos:]
insert('fn life_class_call(', 'if evaluate && !l.discovery && !l.frames[target].discovered', '''
    if !l.discovery {
        print("F ", target, " ", call, " ", l.frame, " ", if evaluate { 1 } else { 0 });
    }''')
insert('fn life_function(', 'let body_node = body;', '''
    if !l.discovery { print("B ", target, " ", call); }''')
insert('fn life_shrink_array(', 'if cacheable {\n        if l.shrink_clean.len', '''
    print("S ", l.frame, " ", cur_sh_act, " ", receiver.place, " ", receiver.type_id, " ", cur_sh_ep, " ", cur_sh_gep, " ", if balanced { 1 } else { 0 }, " ", fh.top_seq, " ", fh.top_step);''')
insert('fn life_shrink_array(', 'l.asked.clear();', 'print("M");')
life.write_text(src)
