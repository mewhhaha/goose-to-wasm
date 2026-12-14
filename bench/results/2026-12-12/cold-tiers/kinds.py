from pathlib import Path
import sys

p = Path(sys.argv[1]) / "selfhost/checker_lifetimes.goose"
s = p.read_text()
a = s.index("fn life_replay(")
b = s.index("fn life_export_provenance", a)
part = s[a:b]
part = part.replace(
    "var effect = l.effects[at]; var mapped = false;",
    """let k_dbg = l.effects[at].kind;
        let item_dbg = l.effects[at].places;
        print("K ", if l.discovery { 0 } else { 1 }, " ", frame, " ", k_dbg as i64, " ", item_dbg as i64, " ", if item_dbg >= 0 { l.sets[item_dbg].count as i64 } else { -1 }, " ", at);
        var effect = l.effects[at]; var mapped = false;""",
)
p.write_text("import os;\n" + s[:a] + part + s[b:])
