#!/usr/bin/env python3
"""Attribute aborted private prefix checks to their first observed rejection."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re


WORKERS = {
    "check_body_write": "out.base + index",
    "check_body_type": "id",
    "check_body_local": "id",
    "check_body_statement": "child",
    "check_body_block": "node",
    "check_body_call": "n.left",
    "check_body_match": "n.left",
    "check_body_aggregate": "n.left",
    "check_body_expr": "id",
}


def instrument(source, output, sites):
    text = source.read_text()
    descriptions = []
    for name, node in WORKERS.items():
        lines = re.search(rf"^(?:(?:recursive|inline) )?fn {name}\(.*?^}}", text, re.S | re.M)
        assert lines, name
        body = lines[0]

        def annotate(match):
            preceding = body[:match.start()].rsplit("\n", 1)[-1].strip()
            descriptions.append(dict(function=name, site=preceding + match[0]))
            return (f"check_body_record_rejection(out, {len(descriptions) - 1}, {node}); " + match[0])

        updated = re.sub(r"\breturn (?:-1|false);", annotate, body)
        text = text[:lines.start()] + updated + text[lines.end():]
    for struct_name in ("CheckBatchOut", "CheckBodyBatch"):
        anchor = f"struct {struct_name} {{"
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor + "\n    rejected_at: i64 = -1, rejected_node: i64 = -1,")
    anchor = "inline fn check_body_write(out:"
    assert text.count(anchor) == 1
    text = text.replace(anchor, """inline fn check_body_record_rejection(out: CheckBatchOut&, site: i64, node: i64) {
    if out.rejected_at < 0 { out.rejected_at = site; out.rejected_node = node; }
}
""" + anchor)
    anchor = "        let suspended = !resuming && checkpoint && checkpoint.statement >= 0;"
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + """
        item.rejected_at = work.rejected_at; item.rejected_node = work.rejected_node;
""")
    anchor = "        if item.status != CHECK_BODY_PREFIX { continue; }"
    assert text.count(anchor) == 1
    text = text.replace(anchor, """
        let failed = item.rejected_node;
        var line: u8[>..] = [];
        line.append("BODY_REJECTION "); line.format(item.function_node);
        line.push(32); line.format(item.rejected_at);
        line.push(32); line.format(if failed >= 0 && failed < p.nodes.len { p.nodes[failed].kind as i64 } else { -1 });
        line.push(32); line.format(item.reloc_count);
        line.push(10); write_stderr(line);
""" + anchor)
    output.write_text(text)
    sites.write_text(json.dumps(descriptions, indent=2) + "\n")


def summarize(args):
    sites = json.loads(args.sites.read_bytes())
    names = {int(number): name for name, number in
             re.findall(r"^let (N_[A-Z_]+): i64 = (\d+);", args.model.read_text(), re.M)}
    with gzip.open(args.trace, "rt") as trace:
        costs = Counter()
        for line in trace:
            owner, _, phase, ns = map(int, line.split())
            if phase in (0, 1):
                costs[owner] += ns
    diagnostics = []
    groups = defaultdict(list)
    parsed = {}
    with gzip.open(args.log, "rb") as log:
        for line in log:
            if line.startswith(b"BODY_REJECTION "):
                body, site, kind, retained = map(int, line.split()[1:])
                assert body not in parsed, body
                parsed[body] = (site, kind)
                groups[(site, kind)].append((body, retained))
            elif not line.startswith((b"widened body ", b"body prefixes ", b"body precheck ")):
                diagnostics.append(line)
    meta = json.loads(args.reference.read_bytes())
    digest = hashlib.sha256(args.wasm.read_bytes()).hexdigest()
    errors = hashlib.sha256(b"".join(diagnostics)).hexdigest()
    assert (digest, errors) == (meta["wasm"], meta["stderr"]), (digest, errors)
    by_kind = []
    for (site, kind), bodies in groups.items():
        cost = sum(costs[body] for body, _ in bodies)
        hottest = sorted(((costs[body], body) for body, _ in bodies if body in costs), reverse=True)[:5]
        by_kind.append(dict(**(sites[site] if site >= 0 else {"function": "completed", "site": ""}),
                            kind=names.get(kind, str(kind)), candidates=len(bodies),
                            measured=sum(body in costs for body, _ in bodies),
                            retained=sum(n for _, n in bodies), body_and_argument_ms=cost / 1e6,
                            hottest=[{"node": body, "ms": ns / 1e6} for ns, body in hottest]))
    by_kind.sort(key=lambda row: row["body_and_argument_ms"], reverse=True)
    args.report.write_text(json.dumps(dict(wasm=digest, diagnostics=errors, candidates=len(parsed),
                                           groups=by_kind), indent=2) + "\n")
    for row in by_kind[:12]:
        print(row["body_and_argument_ms"], row["candidates"], row["kind"], row["function"], row["site"])


parser = argparse.ArgumentParser(description=__doc__)
sub = parser.add_subparsers(dest="action", required=True)
edit = sub.add_parser("instrument")
for name in ("source", "output", "sites"):
    edit.add_argument(name, type=Path)
report = sub.add_parser("summarize")
for name in ("model", "sites", "trace", "reference", "log", "wasm", "report"):
    report.add_argument(name, type=Path)
args = parser.parse_args()
if args.action == "instrument":
    instrument(args.source, args.output, args.sites)
else:
    summarize(args)
