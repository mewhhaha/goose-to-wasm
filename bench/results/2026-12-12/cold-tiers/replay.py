"""Measure summary replay traffic on a disposable serial compiler."""

from pathlib import Path
import sys

p = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = p.read_text()
a = s.index("fn life_replay(")
b = s.index("fn life_export_provenance", a)
part = s[a:b]
part = part.replace(
    "while at >= 0 {",
    """let phase = if l.discovery { 0 } else { 1 };
    var scanned = 0; var kept = 0;
    while at >= 0 {
        scanned += 1;""",
    1,
)
part = part.replace(
    "var effect = l.effects[at]; var mapped = false;",
    """kept += 1;
        var effect = l.effects[at]; var mapped = false;""",
)
k = part.rindex("}")
part = (
    part[:k]
    + """    print("R ", phase, " ", frame, " ", if summary { 1 } else { 0 }, " ", m.count, " ", scanned, " ", kept);
"""
    + part[k:]
)
p.write_text("import os;\n" + s[:a] + part + s[b:])
