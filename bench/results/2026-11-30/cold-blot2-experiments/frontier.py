"""Install a frozen-input counterfactual for the repeated class-evaluation screen."""
import argparse
from collections import defaultdict
from pathlib import Path

from analyze import load


def once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


def make_plan(trace, out):
    rows, edges, *_ = load(trace)
    children = defaultdict(set)
    for _, _, frame, sig, activation, _ in edges:
        if activation >= 0:
            children[activation].add((frame, sig))
    stable_version = set()
    stable_no_writes = set()
    stable_no_visible = set()
    previous = {}
    for i, row in enumerate(rows):
        frame, iteration = row["frame"], row["pass"]
        key = (iteration, frame)
        if row["validation"]:
            continue
        prev = previous.get(frame)
        previous[frame] = i
        if prev is None or not row["was_discovered"] or row["stamp_changed"] or row["summary"]:
            continue
        if children[i] != children[prev] or row["changed_calls"]:
            continue
        stable_version.add(key)
        if row["changed_stores"] or row["revision"]:
            continue
        stable_no_writes.add(key)
        if row["assumes"] or row["shrinks"] or row["effects"] or row["returned_refs"]:
            continue
        stable_no_visible.add(key)
    # A frame may run twice in one pass. The table may only skip the individual
    # frame/pass pair when every execution in that slot satisfies its conditions.
    cardinality = defaultdict(int)
    for row in rows:
        if not row["validation"]:
            cardinality[(row["pass"], row["frame"])] += 1
    cases = dict(unchanged=stable_version, readonly=stable_no_writes, invisible=stable_no_visible)
    for name, values in cases.items():
        entries = [(p, f) for p, f in sorted(values) if cardinality[(p, f)] == 1]
        with (out / "plans" / name).open("w") as writer:
            for p, f in entries:
                writer.write(f"{p} {f}\n")
        print(name, len(entries))


def install(source, fingerprint):
    s = source.read_text()
    s = "import os;\n" + s if "import os;" not in s else s
    s = once(s, "fn life_effect(p:", Path(__file__).with_name("frontier.inc").read_text() + "\nfn life_effect(p:")
    s = once(s, "fn check_lifetimes(", fingerprint.read_text() + "\nfn check_lifetimes(")
    s = once(s, "    if evaluate { life_class_eval(p, l, target, c.sets); }",
             "    if evaluate && !frontier_skip(l, target) { life_class_eval(p, l, target, c.sets); }")
    s = once(s, "    var reclaim_at: i64 = 28000000;",
             "    frontier_start(p);\n    var reclaim_at: i64 = 28000000;")
    s = once(s, "    l.settled_global_epoch = l.global_epoch; l.settled_global_refs",
             '    if frontier_fingerprint { dbg_fingerprint(p, l, "discovery"); }\n'
             "    l.settled_global_epoch = l.global_epoch; l.settled_global_refs")
    s = once(s, "    l.frame = 0;\n    l.types_frozen = false;",
             '    if frontier_fingerprint { dbg_fingerprint(p, l, "validation"); }\n'
             "    frontier_report();\n    l.frame = 0;\n    l.types_frozen = false;")
    s = once(s, "        life_export_provenance(p, l);",
             "        life_export_provenance(p, l);\n        if frontier_fingerprint { dbg_proofs(p); }")
    source.write_text(s)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trace", required=True, type=Path)
    p.add_argument("--fingerprint", required=True, type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    (args.output / "plans").mkdir(exist_ok=True)
    make_plan(args.trace, args.output)
    install(args.output / "selfhost/checker_lifetimes.goose", args.fingerprint)


if __name__ == "__main__":
    main()
