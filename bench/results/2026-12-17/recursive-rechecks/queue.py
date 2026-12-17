"""Instrument a disposable worklist source copy after instrument.py."""

import sys
from pathlib import Path

src = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = src.read_text()
anchor = "    var cursor: i64 = 0;\n    while cursor < l.recheck_queue.len {"
assert s.count(anchor) == 1
s = s.replace(anchor, "    let seeded = l.recheck_queue.len;\n" + anchor)
anchor = "    return l.recheck_queue.len != 0;"
assert s.count(anchor) == 1
s = s.replace(
    anchor,
    """    var record: u8[>..] = [];
    record.append("QUEUE"); dbg_kv(record, "head", head);
    dbg_kv(record, "nodes", l.recheck_nodes.len + 1);
    dbg_kv(record, "edges", l.readers.len);
    dbg_kv(record, "seeds", seeded);
    dbg_kv(record, "dirty", l.recheck_queue.len);
    if head_ok { record.append(" stable"); }
    record.push('\\n'); write_stderr(record);
"""
    + anchor,
)
src.write_text(s)
