"""Install contiguous append blocks and specialize their in-place relocation."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


anchor = "static void live_conflict(uint32_t row,"
replace(anchor, Path(__file__).with_name("append.c").read_text() + "\n" + anchor)
replace("""    for (int64_t i = m->first; i < m->wlen; i++) {
        int64_t slot = m->alias[i - m->first];
        if (slot < m->plen) continue;
        LiveNode row;
        memcpy(&row, live_append(appends, i), sizeof row);
        row = live_move_node(row, tags[i - m->first]);
        memcpy(out.data + (size_t)slot * sizeof row, &row, sizeof row);
    }""",
        "    install_append_blocks((LiveNode *)out.data, appends, m, tags, m->plen);")
replace("""    for (int64_t i = map->first; i < map->wlen; ++i) {
        int64_t target = map->alias[i - map->first];
        if (target >= plan->prior_len) {
            LiveNode row;
            memcpy(&row, live_append(plan->appends, i), sizeof row);
            live_projected[target] = live_move_node(row, tags[i - map->first]);
        }
    }""",
        "    install_append_blocks(live_projected, plan->appends, map, tags, plan->prior_len);")
args.output.write_text(source)
