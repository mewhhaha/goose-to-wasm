"""Install structural lifetime fingerprints in a disposable compiler source copy."""
import argparse
from pathlib import Path

arg = argparse.ArgumentParser(description=__doc__)
arg.add_argument("source_copy", type=Path)
args = arg.parse_args()
helper = Path(__file__).resolve().parents[2] / "2026-11-19/lifetime-store-delivery/tools/fingerprint.inc"
path = args.source_copy / "selfhost/checker_lifetimes.goose"
source = path.read_text()
for anchor, replacement in [
    ("import model;", "import model;\nimport os;"),
    ("fn check_lifetimes(", helper.read_text() + "\nfn check_lifetimes("),
    ("        l.pass += 1;\n", '        l.pass += 1; dbg_fingerprint(p, l, "begin");\n'),
    ("    l.watch_stores = false; l.discovery = false;", '    dbg_fingerprint(p, l, "discovered");\n    l.watch_stores = false; l.discovery = false;'),
    ("        life_export_provenance(p, l);", '        dbg_fingerprint(p, l, "validated");\n        life_export_provenance(p, l); dbg_proofs(p);'),
]:
    assert source.count(anchor) == 1, anchor
    source = source.replace(anchor, replacement)
path.write_text(source)
