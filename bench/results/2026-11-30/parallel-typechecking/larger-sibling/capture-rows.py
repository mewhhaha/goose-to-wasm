"""Inspect changed rows and rebuild selected generated names from ordered IDs."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

TOKEN = np.dtype([
    ("integer", "<i8"),
    *((key, "<i4") for key in ("start", "end", "text_start", "text_len", "line")),
    ("source", "<u2"), ("kind", "u1"), ("flags", "u1"),
])
PREFIX = b"__goose_operation"


def collect_changes(fork, work, before, after):
    report = {}
    for table in fork.tables:
        base, worker, coordinator, ordered = (s[table] for s in (fork, work, before, after))
        if not any(map(len, (base, worker, coordinator, ordered))):
            continue
        n = min(map(len, (base, worker, coordinator, ordered)))
        changed = {name: np.any(base[:n] != image[:n], axis=1)
                   for name, image in (("worker", worker), ("predecessor", coordinator))}
        combined = changed["worker"] & changed["predecessor"]
        overlap = int(np.count_nonzero(combined))
        overlap_differs = (int(np.count_nonzero(np.any(worker[:n][combined] != coordinator[:n][combined],
                                                      axis=1))) if overlap else 0)
        report[table] = dict(width=next(image.shape[1] for image in (base, worker, coordinator, ordered)
                                        if len(image)),
                             lengths=[len(image) for image in (base, worker, coordinator, ordered)],
                             worker_prefix_writes=int(np.count_nonzero(changed["worker"])),
                             predecessor_prefix_writes=int(np.count_nonzero(changed["predecessor"])),
                             shared_prefix_writes=overlap, shared_different_raw_rows=overlap_differs)
    return report


def node_field_diff(fork, work, before, after, typed, node_type):
    old, worker, predecessor, ordered = (typed(s, "Program.nodes", node_type)
                                          for s in (fork, work, before, after))
    n = len(old)
    prefix = slice(0, n)
    changed = np.zeros(n, dtype=bool)
    field_bytes = 0
    rows = {}
    for name in node_type.names:
        w = worker[name][prefix]
        p = predecessor[name][prefix]
        initial = old[name]
        own = w != initial
        changed |= own
        count = int(np.count_nonzero(own))
        overlap = own & (p != initial)
        rows[name] = dict(worker_writes=count,
                          ordered_writes=int(np.count_nonzero(ordered[name][prefix] != p)),
                          overlap_different_raw_values=int(np.count_nonzero(overlap & (w != p))))
        field_bytes += count * w.dtype.itemsize * 2
    changed_rows = int(np.count_nonzero(changed))
    # Index plus complete before/after row, or index, 16-bit changed-field
    # mask and just those fields' before/after bytes. Appended rows excluded.
    return dict(fields=rows, changed_rows=changed_rows,
                sparse_whole_row_bytes=changed_rows * (4 + 2 * node_type.itemsize),
                changed_field_bytes=field_bytes + changed_rows * 6)


def encode_suffix(n):
    out = bytearray()
    while True:
        n, digit = divmod(n, 26)
        out.append(ord("a") + digit)
        if not n:
            return bytes(out)


def rendered_name(image, token):
    start, end = (int(token[k]) for k in ("start", "end"))
    return image["Program.text"][start:end].tobytes()


def audit_names(fork, work, ordered, matching, typed, node_type):
    f_tokens = len(fork["Program.tokens"])
    w_nodes = typed(work, "Program.nodes", node_type)
    o_nodes = typed(ordered, "Program.nodes", node_type)
    local_tokens = typed(work, "Program.tokens", TOKEN)
    ordered_tokens = typed(ordered, "Program.tokens", TOKEN)
    names = []
    for rel in matching:
        wi, oi = rel["worker"], rel["ordered"]
        assert wi >= f_tokens and oi >= f_tokens
        before, after = rendered_name(work, local_tokens[wi]), rendered_name(ordered, ordered_tokens[oi])
        assert before.startswith(PREFIX) and after.startswith(PREFIX)
        digits = before[len(PREFIX):]
        assert digits and all(ord("a") <= ch <= ord("z") for ch in digits)
        w_node = sum((ch - ord("a")) * 26**power for power, ch in enumerate(digits))
        assert w_nodes[w_node]["token"] == wi
        candidates = np.flatnonzero((o_nodes["token"] == oi) & (o_nodes["kind"] == 3))
        assert len(candidates) == 1
        o_node = int(candidates[0])
        computed = PREFIX + encode_suffix(o_node)
        assert computed == after
        site, op = map(int, rel["origin"].split(":"))
        for nodes, node in ((w_nodes, w_node), (o_nodes, o_node)):
            assert nodes[node]["aux"] == op
            assert nodes[nodes[node]["right"]]["token"] == site
        names.append(dict(worker_node=w_node, ordered_node=o_node, site=site, operator=op,
                          worker_token=wi, ordered_token=oi, old=before.decode(), rebuilt=after.decode()))
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for item in ("images", "layout", "prior_scripts", "operation_map", "out"):
        parser.add_argument("--" + item.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--pair", default="9721:9854:660668")
    args = parser.parse_args()
    sys.path.insert(0, str(args.prior_scripts.resolve()))
    from images import load_images
    from relocate import NODE, typed

    fork, work, before, after = load_images(args.images, args.layout)
    traces = json.loads(args.operation_map.read_text())
    names = next(x["aliases"] for x in traces if x["pair"] == args.pair and x["jobs"] == 8
                 and x["exchange"] == "trace")
    report = dict(pair=args.pair, tables=collect_changes(fork, work, before, after),
                  operation_names=audit_names(fork, work, after, names, typed, NODE),
                  node_mutations=node_field_diff(fork, work, before, after, typed, NODE))
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print("Rebuilt exact names:", len(report["operation_names"]))
    for label in ("Program.nodes", "Program.tokens", "Program.types", "Checker.specializations"):
        print(label, report["tables"][label])


if __name__ == "__main__":
    main()
