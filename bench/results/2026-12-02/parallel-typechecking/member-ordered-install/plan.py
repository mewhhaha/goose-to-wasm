#!/usr/bin/env python3
"""Encode a guarded member transfer with only the worker rows it consumes."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
import runpy
import struct


@dataclass
class Run:
    row: int
    source: int | None
    before: bytes
    after: bytes
    worker_before: bytes = b""
    worker_after: bytes = b""
    appended: bool = False
    count: int = 1


def key_for(table, token_limit, symbol_limit):
    def token(n):
        return n if n < token_limit else -2

    def symbol(n):
        return n if n < symbol_limit else -2

    if table in (4, 46):  # Nodes and saved syntax.
        return lambda row: (struct.unpack_from("<i", row, 16)[0], token(struct.unpack_from("<i", row, 20)[0]))
    if table == 5:  # Type kind.
        return lambda row: struct.unpack_from("<q", row)[0]
    if table == 10:  # Declaration name and symbol flags.
        return lambda row: (token(struct.unpack_from("<q", row)[0]), struct.unpack_from("<q", row, 40)[0])
    if table == 30:  # Scope depth and whether it has declarations.
        return lambda row: (struct.unpack_from("<q", row, 16)[0], row[56:62])
    if table == 36:  # Effect root and kind.
        return lambda row: (symbol(struct.unpack_from("<q", row, 8)[0]), struct.unpack_from("<q", row, 16)[0])
    return None


def runs(table, ordered, worker, common_tokens, common_symbols):
    width = ordered.width
    if worker:
        assert worker.width == width
    active = None

    def append(row):
        nonlocal active
        if active and active.appended == row.appended and active.row + active.count == row.row and (
            (active.source is None and row.source is None) or
            (active.source is not None and row.source == active.source + active.count)
        ):
            active.before += row.before
            active.after += row.after
            active.worker_before += row.worker_before
            active.worker_after += row.worker_after
            active.count += 1
            return None
        previous, active = active, row
        return previous

    for row, (before, after) in sorted(ordered.writes.items()):
        match = worker.writes.get(row) if worker else None
        if match:
            emitted = append(Run(row, row, before, after, *match))
        else:
            emitted = append(Run(row, None, before, after))
        if emitted:
            yield emitted
    if ordered.resize:
        first, end = ordered.resize
        assert end > first
        match = {}
        if worker and worker.resize:
            wfirst, wend = worker.resize
            key = key_for(table, common_tokens, common_symbols)
            if key:
                left = [key(ordered.appended[i:i + width]) for i in range(0, len(ordered.appended), width)]
                right = [key(worker.appended[i:i + width]) for i in range(0, len(worker.appended), width)]
                for block in SequenceMatcher(None, left, right, autojunk=False).get_matching_blocks():
                    match.update((block.a + offset, block.b + offset) for offset in range(block.size))
            elif end - first == wend - wfirst:
                match = {i: i for i in range(end - first)}
        for i in range(end - first):
            after = ordered.appended[i * width:(i + 1) * width]
            source = match.get(i)
            worker_after = b"" if source is None else worker.appended[source * width:(source + 1) * width]
            emitted = append(Run(first + i, None if source is None else wfirst + source,
                                 b"", after, worker_after=worker_after, appended=True))
            if emitted:
                yield emitted
    if active:
        yield active


def encode(reader, capture, output):
    load = runpy.run_path(str(reader))["read"]
    ordered, worker = [load(Path(f"{capture}.{lane}")) for lane in ("ordered", "worker")]
    inputs, outputs = [], []
    payload = bytearray()
    stats = defaultdict(lambda: {"worker": 0, "identity": 0, "fixed": 0})
    common_tokens = min(s.spans["tokens"][1] for s in (ordered, worker))
    common_symbols = min(s.spans["symbols"][1] for s in (ordered, worker))

    def intern(data):
        offset = len(payload)
        payload.extend(data)
        return offset

    size = 0
    for table, rows in sorted(ordered.tables.items()):
        width = rows.width
        other = worker.tables.get(table)
        grow_ordered = grow_worker = True
        for run in runs(table, rows, other, common_tokens, common_symbols):
            assert len(run.after) == width * run.count
            grow = rows.resize if run.appended and grow_ordered else (-1, -1)
            if run.appended:
                grow_ordered = False
            source = -1
            difference = run.after
            if run.source is not None:
                assert len(run.worker_after) == len(run.after)
                worker_grow = other.resize if run.appended and grow_worker else (-1, -1)
                if run.appended:
                    grow_worker = False
                source = len(inputs)
                inputs.append((table, run.source, width, run.count, *worker_grow,
                               intern(run.worker_before) if run.worker_before else -1,
                               intern(run.worker_after), size))
                size += len(run.worker_after)
                difference = bytes(a ^ b for a, b in zip(run.after, run.worker_after, strict=True))
                stats[table]["worker"] += len(difference)
                stats[table]["identity"] += difference.count(0)
            else:
                stats[table]["fixed"] += len(difference)
            outputs.append((table, run.row, width, run.count, *grow,
                            intern(run.before) if run.before else -1, intern(difference), source))

    header = bytearray()

    def write(*values):
        header.extend(struct.pack(f"<{len(values)}q", *values))

    write(0x474F4F5345504C31, len(inputs), len(outputs), len(ordered.spans))
    for lane in (worker, ordered):
        for column in (1, 2):
            write(*(span[column] for span in lane.spans.values()))
        for before, after in (lane.program, lane.checker):
            write(len(before), intern(before), intern(after))
    for block in inputs:
        write(*block)
    write(size)
    for block in outputs:
        write(*block)
    output.write_bytes(header + payload)
    return {"input_runs": len(inputs), "output_runs": len(outputs), "transferred_bytes": size,
            "ordered_bytes": sum(v["worker"] + v["fixed"] for v in stats.values()),
            "tables": stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(encode(args.reader, args.capture, args.output), indent=2))
