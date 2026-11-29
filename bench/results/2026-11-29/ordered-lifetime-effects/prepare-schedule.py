"""Measure the cost and semantic changes of class discovery passes."""
import argparse
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selfhost", type=Path)
    args = parser.parse_args()
    path = args.selfhost / "checker_lifetimes.goose"
    source = path.read_text()

    def replace(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    # Site identifiers are line numbers in the already prepared source.
    # Root and stored-version updates include the exact target and set.
    contexts = {
        "life_add_contents": ("root", "next"),
        "life_own_store": ("root", "next"),
        "life_bind": ("cell", "next"),
        "life_class_check": ("frame", "at"),
        "life_effect_merge": ("frame", "previous"),
        "life_effect": ("frame", "index"),
        "life_readback": ("r.root as i64", "mask"),
    }
    fn = ""
    encoded = []
    for lineno, line in enumerate(source.splitlines(keepends=True), 1):
        match = re.match(r"(?:inline |recursive )?fn (\w+)\(", line)
        if match:
            fn = match[1]
        if "l.revision += 1" in line:
            root, value = contexts.get(fn, ("-1", "-1"))
            if fn == "life_add_contents" and "l.roots[root].stored" in line:
                value = "held"
            line = line.replace(
                "l.revision += 1",
                f'l.revision += 1; if schedule_trace {{ schedule_revision(l, {lineno}, "{fn}", {root}, {value}); }}',
            )
        encoded.append(line)
    source = "".join(encoded)
    replace("fn ordered_start()", Path(__file__).with_name("schedule.inc").read_text() + "\nfn ordered_start()")
    replace("    ordered_start();\n", "    ordered_start();\n    schedule_start();\n")
    replace("    ordered_emit();\n", "    ordered_emit();\n    schedule_emit();\n")
    replace('        if ordered_fingerprints { dbg_fingerprint(p, l, "begin"); }',
            '''        if ordered_fingerprints { dbg_fingerprint(p, l, "begin"); }
        let schedule_clock = if schedule_active { clock_ns() } else { 0 };
        if schedule_trace {
            life_save_round(l, checkpoint);
            schedule_begin(l);
        }''')
    replace("        let changes = l.revision - before;", """        let changes = l.revision - before;
        if schedule_active { schedule_pass(l, changes, clock_ns() - schedule_clock); }
        if schedule_trace { schedule_boundary(l, checkpoint); }""")
    replace("        if settled { break; }\n        l.watch_stores",
            """        if settled || !l.isl.enabled && schedule_limit == l.pass { break; }
        l.watch_stores""")
    path.write_text(source)


if __name__ == "__main__":
    main()
