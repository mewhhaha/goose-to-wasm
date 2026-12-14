"""Log the first unmet reuse condition and the holders filtered by future uses."""
from pathlib import Path
import sys
life = Path(sys.argv[1]) / 'selfhost/checker_lifetimes.goose'
src = 'import os;\n' + life.read_text()
def insert(anchor, code):
    global src
    pos = src.index(anchor, src.index('fn life_shrink_array('))
    src = src[:pos] + code + '\n        ' + src[pos:]
insert('if entry.place == receiver.place', '''
        if entry.place != receiver.place || entry.type_id != receiver.type_id { print("key"); }
        else if entry.frame != l.frame || entry.act != cur_sh_act { print("frame"); }
        else if entry.epoch != cur_sh_ep { print("local"); }
        else if entry.g_epoch != cur_sh_gep { print("global"); }
        else { print("future"); }''')
insert('l.asked.clear();', 'print("scan");')
insert('let is_glob = l.cell_keys[candidate].global;', 'print("visit");')
if 'let omitted = entry.omitted;' in src:
    insert('let omitted = entry.omitted;', 'print("retry");')
    insert('omitted = if omitted', 'print("unused ", candidate);')
else:
    insert('all_checked = false; continue; }\n        let place', 'print("unused ", candidate);')
insert('let place = life_root_set(l, root);\n        var a = cell_type;', 'print("used ", candidate, " ", if is_glob { 1 } else { 0 });')
insert('if cacheable && !any_into', '''print("end ", if globals_all_safe { 1 } else { 0 }, " ", if all_checked { 1 } else { 0 }, " ", if any_into { 1 } else { 0 }, " ", l.holder_glob_words, " ", if fast_future_globals { 1 } else { 0 }, " ", if skip_globals { 1 } else { 0 });''')
life.write_text(src)
