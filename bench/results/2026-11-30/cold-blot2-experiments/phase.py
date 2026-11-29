"""Constant-fold the class-evaluation phase for two independently compiled entries."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("path", type=Path)
args = p.parse_args()
s = args.path.read_text()
start = s.index("recursive fn life_class_eval(")
end = s.index("fn life_set_is_shallow_for(", start)
body = s[start:end]
header = body.splitlines()[0]
dispatch = header + """
    if l.discovery { life_discover_class(p, l, target, sets); }
    else { life_validate_class(p, l, target, sets); }
}
"""
assert body.count("l.discovery") == 6
discovery = body.replace("life_class_eval", "life_discover_class", 1).replace("l.discovery", "true")
validation = body.replace("life_class_eval", "life_validate_class", 1).replace("l.discovery", "false")
args.path.write_text(s[:start] + dispatch + discovery + validation + s[end:])
