"""Add read-only probes to a disposable copy of the exact native bootstrap seed."""

import gzip
import hashlib
import sys
from pathlib import Path

src = gzip.decompress(Path("bootstrap/seed.c.gz").read_bytes())
assert (
    hashlib.sha256(src).hexdigest()
    == "c9772d915b22af517347e19dc9a37c593c16a193500451a76bb7123cfe13b088"
)
lines = src.decode().splitlines(keepends=True)


def insert(n, expect, code, after=False):
    old = lines[n - 1]
    if expect not in old:
        raise ValueError((n, old))
    lines[n - 1] = old + code + "\n" if after else code + "\n" + old


headers = '#include "probe.h"'
if "settle" in sys.argv:
    insert(679838, "g_fn321335(", headers + '\n#include "settle.h"')
    insert(679839, "g_stack_check", "struct lp_body *lp_iteration;", True)
    insert(681969, "g_fn339405(", "uint64_t lp_before=lp_read(0),lp_children=children;")
    insert(
        681969,
        "g_fn339405(",
        "lp_iteration=finish_body(g_s38647,g_s8636,g_s38733,lp_before,lp_children);",
        True,
    )
    insert(
        682700,
        "g_s38779=g_v1778;",
        """lp_iteration->dirty=g_s38760;
    lp_iteration->store_ok=g_s38776;
    lp_iteration->recursive=g_s38768;
    lp_iteration->own_change=g_s38772;
    lp_iteration->child_change=g_s38773;
    lp_iteration->certified=g_s38735;
    lp_iteration->scc=g_s38739;
    lp_iteration->scc_change=g_s38779;""",
        True,
    )
    insert(682757, "goto g_label753;", "lp_iteration->redo=1;")
    insert(682826, "goto g_label753;", "lp_iteration->redo=2;")
    insert(986420, "g_return:;", "save_bodies();", True)
elif "shadow" in sys.argv:
    insert(630356, "g_fn295073(", headers + '\n#include "shadow.h"')
    insert(728771, "g_fn349633(", "lp_enter_replay();", True)
    insert(729738, "g_fn298155(", "lp_array(g_s38994);")
    insert(729738, "g_fn298155(", "lp_reset();", True)
    insert(633808, "g_fn295328(", "lp_begin_check();")
    insert(633808, "g_fn295328(", "lp_end_check(g_v1129);", True)
    insert(986420, "g_return:;", "lp_finish();", True)
elif "shrink" in sys.argv:
    headers += '\n#include "shrink.h"'
    insert(630356, "g_fn295073(", headers)
else:
    insert(679838, "g_fn321335(", headers)
insert(978145, "g_fn448215(", "lp_start();", True)
insert(983844, "g_fn388165(", "lp_mark(2);")
insert(983856, "g_fn399097(", "lp_mark(3);")
insert(983856, "g_fn399097(", "lp_mark(4);", True)
insert(984473, "g_s36474=g_v3219;", "lp_mark(10+g_v3216);", True)
insert(984723, "g_v3366=!g_v3220;", "lp_mark(5);")
insert(985370, "g_fn447415(", "lp_mark(6);")
insert(985370, "g_fn447415(", "lp_mark(7);", True)
insert(985528, "g_fn446570(", "lp_mark(8);")
insert(985540, "g_fn356565(", "lp_mark(9);")
insert(985540, "g_fn356565(", "lp_mark(10);", True)
insert(986420, "g_return:;", "lp_end();", True)
if "visits" in sys.argv:
    insert(
        679839,
        "g_stack_check",
        "int64_t lp_fn=-1;uint64_t lp_t0=lp_read(0),lp_sub=lp_nested;",
        True,
    )
    insert(680017, "g_s38647=g_v4;", "lp_fn=g_v4;", True)
    insert(684031, "g_return:;", "lp_exit(lp_fn,g_s8636,lp_t0,lp_sub);", True)
    for n, i, program, state, node in [
        (707717, 0, 8700, 8701, 8702),
        (710215, 1, 8707, 8708, 8709),
    ]:
        insert(
            n,
            "g_base,",
            f"""if(g_s{node}>=0){{
        GRef obj=g_element_unchecked(((const g_t40*)g_ptr(g_s{program}))->f5,3,-1,0,64,g_s{node});
        lp_hit({i},g_load_nn_5(g_s{state}+2875),g_s{node},((const g_t17*)g_ptr(obj))->f2);
        }}""",
            True,
        )
    insert(
        687778,
        "g_fn326384(",
        "lp_hit(2,g_load_nn_5(g_s8678+2875),g_s8680,g_s8679);",
        True,
    )
if "shrink" in sys.argv:
    for code, n in enumerate(
        [630425, 630510, 630567, 630586, 630623, 630668, 631951], 1
    ):
        insert(n, "goto g_return;", f"log_reason({code});")
    insert(631941, "g_fn295073", "log_reason(8);")
    insert(632227, "g_fn244341", "log_step(1);")
    insert(633483, "g_element_at_nn", "log_step(2);")
    insert(633815, "g_element_at_nn", "log_step(3);")
    insert(633930, "g_element_at_nn", "log_step(4);")
    insert(
        729658,
        "g_s38996=g_v436;",
        "start_offer(g_load_nn_5(g_s8829+2875),g_s8830,g_s8833,g_s38995,g_s38982,g_s38994,g_load_nn_5(g_s8829+2908)-g_load_nn_5(g_s8829+2998));",
        True,
    )
    insert(729701, "g_v463=g_s38996", "mapped_offer(g_s38996);")
    insert(729742, "g_v487=g_s38992", "end_offer();")
    insert(986420, "g_return:;", "save_offers();", True)
Path(sys.argv[1]).write_text("".join(lines))
