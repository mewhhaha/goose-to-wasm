"""Specialize the normal ID lookup while preserving reverse replay."""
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


begin = source.index("static int64_t live_node_id(int domain, int64_t id) {")
end = source.index("\n}\n", begin) + 2
function = source[begin:end]
start = function.index("        const ReverseRelocation *m")
stop = function.index("    }\n    const OwnedMap *m", start)
reverse = "\n".join(line[4:] for line in function[start:stop].strip("\n").splitlines())
replace(function, """/* Keep the reverse replay's external lookup and diagnostics out of the
   normal ordered installer. Constant domains then select their map directly. */
static GS_NOINLINE int64_t reverse_live_node_id(int domain, int64_t id) {
""" + reverse + """
}

static GS_INLINE int64_t ordered_live_node_id(int domain, int64_t id) {
    const OwnedMap *map = &native_maps[domain];
    uint64_t index = (uint64_t)id - (uint64_t)map->first;
    return index < (uint64_t)(map->wlen - map->first) ? map->alias[index] : id;
}

static GS_INLINE int64_t live_node_id(int domain, int64_t id) {
    if (__builtin_expect(reverse_relocation.external != NULL, 0))
        return reverse_live_node_id(domain, id);
    return ordered_live_node_id(domain, id);
}""")
args.output.write_text(source)
