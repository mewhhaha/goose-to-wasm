"""Generate independent lifetime data-layout experiments in a scratch source copy."""
import argparse
import re
from pathlib import Path


ROOT_FIELDS = (
    "contents live_contents class_pointee stored stored_next first_kill gcell"
)
FRAME_FIELDS = (
    "active summary_version dep_valid dep_dirty_pass dep_clean_pass "
    "dep_change_stamp dep_global_epoch validated validated_global_epoch replay_version "
    "first_summary first_other stored_first stored_version "
    "result assumptions class_stored map_serial"
)
ROOT_ALIASES = {
    "l.sets[root.contents].first": "l.sets[l.root_contents[alt.root].contents].first",
    "holder.contents": "l.root_contents[view.from].contents",
    "root.live_contents != saved.contents": "l.root_contents[saved.root].live_contents != saved.contents",
    "if settled { root.contents } else { root.live_contents }": (
        "if settled { l.root_contents[held.root].contents } else { l.root_contents[held.root].live_contents }"
    ),
    "storage.live_contents": "l.root_contents[alt.root].live_contents",
    "contents: root.live_contents, kills:": "contents: l.root_contents[item.root].live_contents, kills:",
    "{ root.live_contents } else { root.contents }": (
        "{ l.root_contents[alt.root].live_contents } else { l.root_contents[alt.root].contents }"
    ),
    "life_mark_set(marked, r.contents); life_mark_set(marked, r.live_contents)": (
        "life_mark_set(marked, l.root_contents[i].contents); life_mark_set(marked, l.root_contents[i].live_contents)"
    ),
    "l.sets[root.contents].count": "l.sets[l.root_contents[alt.root].contents].count",
    "live_contents: r.live_contents, first_kill:": "live_contents: l.root_contents[i].live_contents, first_kill:",
}


def replace_once(source, before, after):
    assert source.count(before) == 1, before
    return source.replace(before, after)


def hot_first(text, struct, fields):
    start = text.index(f"struct {struct} {{") + len(f"struct {struct} {{")
    stop = text.index("}", start) if struct == "LifeRoot" else text.index("\nstruct LifeIslAlt", start) - 1
    if struct != "LifeRoot":
        stop = text.rindex("}", start, stop + 1)
    body = text[start:stop]
    for name in fields.split()[::-1]:
        match = re.search(rf'(?<![\w/]){name}: [iu][0-9]+ = [-0-9]+,|(?<![\w/]){name}: bool = (?:true|false),|(?<![\w/]){name}: LifeValue = LifeValue \{{\}},', body)
        assert match, name
        decl = match[0].rstrip(",")
        body = f" {decl}," + body[:match.start()] + body[match.end():]
    # The last moved field can be followed by an empty span if it was the only tail.
    return text[:start] + body + text[stop:]


def split_contents(text):
    text = replace_once(text, " contents: i64 = 0, live_contents: i64 = 0, plain_set:", " plain_set:")
    text = replace_once(text, "struct LifeValue", (
        "struct LifeRootContents { contents: i64 = 0, live_contents: i64 = 0 }\n"
        "struct LifeValue"
    ))
    text = replace_once(text, "roots: LifeRoot[>..]&, sets:", (
        "roots: LifeRoot[>..]&, root_contents: LifeRootContents[>..]&, sets:"
    ))
    text = replace_once(text, "var roots: LifeRoot[>..] = [LifeRoot {}]; var sets:", (
        "var roots: LifeRoot[>..] = [LifeRoot {}];\n"
        "    var root_contents: LifeRootContents[>..] = [LifeRootContents {}]; var sets:"
    ))
    text = replace_once(text, "roots: roots, sets: sets,", "roots: roots, root_contents: root_contents, sets: sets,")
    text = text.replace("l.roots.push(LifeRoot", "life_push_root(l, LifeRoot")
    at = text.index("fn life_equal(")
    if text[at - len("inline "):at] == "inline ":
        at -= len("inline ")
    text = text[:at] + (
        "inline fn life_push_root(l: Lifetimes&, root: LifeRoot) {\n"
        "    l.roots.push(root);\n"
        "    l.root_contents.push(LifeRootContents {});\n"
        "}\n"
    ) + text[at:]
    text = re.sub(r"l\.roots(\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\.(?:contents|live_contents)\b)",
                  r"l.root_contents\1", text)
    for before, after in ROOT_ALIASES.items():
        assert before in text, before
        text = text.replace(before, after)

    return text


def dense_mapping(text):
    return replace_once(text, (
        "var out = LifeBuild {}; var at = l.sets[set].first;\n"
        "    while at >= 0 {\n"
        "        var x = l.alts[at]; at = x.next; let k = (x.root as i64) - m.classes;"
    ), (
        "var out = LifeBuild {};\n"
        "    for at in first..first + count {\n"
        "        var x = l.alts[at]; let k = (x.root as i64) - m.classes;"
    ))


def sparse_mapping(text):
    return replace_once(text, '    out.place = life_map_set(p, l, value.place, m) as i32; out.refs = life_map_set(p, l, value.refs, m) as i32; out.contents = life_map_set(p, l, value.contents, m) as i32;\n    out.self_pools = life_map_set(p, l, value.self_pools, m) as i32; out.relative_roots = life_map_set(p, l, value.relative_roots, m) as i32;\n',
                        '    if value.place != 0 { out.place = life_map_set(p, l, value.place, m) as i32; }\n    if value.refs != 0 { out.refs = life_map_set(p, l, value.refs, m) as i32; }\n    if value.contents != 0 { out.contents = life_map_set(p, l, value.contents, m) as i32; }\n    if value.self_pools != 0 { out.self_pools = life_map_set(p, l, value.self_pools, m) as i32; }\n    if value.relative_roots != 0 { out.relative_roots = life_map_set(p, l, value.relative_roots, m) as i32; }\n')


def aligned_alternatives(text):
    before = "byteview: bool = false }"
    location = text.index("struct LifeAlt {")
    final = text.index("\n", location)
    alt = replace_once(text[location:final], before, "byteview: bool = false, padding: u8[5] = [0; 5] }")
    return text[:location] + alt + text[final:]


def scan_slice(text):
    start = text.index("fn life_map_set(")
    end = text.index("recursive fn life_map_value", start)
    body = replace_once(
        text[start:end],
        "    for i in 0..count {\n        let root = l.alts[first + i].root as i64;",
        "    let alternatives = l.alts[first..first + count];\n"
        "    for alt in alternatives {\n        let root = alt.root as i64;",
    )
    return text[:start] + body + text[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("features", nargs="+", choices=["roots", "frames", "split", "map", "slice", "sparse", "alt32"])
    args = parser.parse_args()
    source = args.source.read_text()
    for feature in args.features:
        if feature == "roots":
            source = hot_first(source, "LifeRoot", ROOT_FIELDS)
        elif feature == "frames":
            source = hot_first(source, "LifeFrame", FRAME_FIELDS)
        elif feature == "split":
            source = split_contents(source)
        elif feature == "map":
            source = dense_mapping(source)
        elif feature == "slice":
            source = scan_slice(dense_mapping(source))
        elif feature == "sparse":
            source = sparse_mapping(source)
        else:
            source = aligned_alternatives(source)
    args.output.write_text(source)


if __name__ == "__main__":
    main()
