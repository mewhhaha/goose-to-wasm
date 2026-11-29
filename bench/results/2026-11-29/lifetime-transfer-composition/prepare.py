"""Apply the stand-alone transfer probe to a private copy, with optional state fingerprints."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("--fingerprint-helper", type=Path)
args = parser.parse_args()
source = args.source / "checker_lifetimes.goose"
text = source.read_text()
probe = Path(__file__).with_name("probe.inc").read_text()

def insert(old, new, times=1):
    global text
    assert text.count(old) == times, old
    text = text.replace(old, new)

if "import os;" not in text:
    text = "import os;\n" + text
insert("l.frames.len > LIFE_CONCRETE_FRAMES", "l.frames.len > transfer_limit", 2)
insert("fn life_map_set(p:", "fn life_map_set_reference(p:")
insert("recursive fn life_map_value(p: Program&, l: Lifetimes&, value: LifeValue, m: const LifeMap&) -> LifeValue {",
       probe + "\nrecursive fn life_map_value(p: Program&, l: Lifetimes&, value: LifeValue, m: const LifeMap&, kind: i64 = 0) -> LifeValue {")
# Mark returned references and the two sides of an ordered replay store. Their
# evaluation and publication continue at the existing call sites.
a = text.index("recursive fn life_map_value(")
b = text.index("\n}", a)
chunk = text[a:b].replace("value.refs, m)", "value.refs, m, 0, kind)").replace(
    "value.contents, m)", "value.contents, m, 0, kind)").replace("l.items[item].value, m)", "l.items[item].value, m, kind)")
text = text[:a] + chunk + text[b:]
insert("life_map_value(p, l, l.frames[target].live_result, m)", "life_map_value(p, l, l.frames[target].live_result, m, 1)")
insert("life_map_value(p, l, raw, m)", "life_map_value(p, l, raw, m, 1)")
insert("life_map_set(p, l, uc, m)", "life_map_set(p, l, uc, m, 0, 2)")
insert("life_map_set(p, l, effect.value.contents, m)", "life_map_set(p, l, effect.value.contents, m, 0, 2)")
insert("life_map_set(p, l, effect.places, m, stored)", "life_map_set(p, l, effect.places, m, stored, if stored == 0 { 0 } else { 2 })")
insert("if l.isl.hits > 0 { life_isl_collect_global_shrinks", "transfer_emit();\n    if l.isl.hits > 0 { life_isl_collect_global_shrinks")
i = text.index("fn life_check_attempt(")
j = text.index("{", i) + 1
text = text[:j] + "\n    transfer_start();" + text[j:]
insert("fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {",
       "fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {\n"
       "    if transfer_origins.len > 0 { transfer_origins.clear(); transfer_origins.resize(TRANSFER_SLOTS, TransferOrigin {}); }")
if args.fingerprint_helper:
    helper = args.fingerprint_helper.read_text()
    # The archived helper includes a duplicate env import in old revisions only.
    insert("fn check_lifetimes(", helper + "\nfn check_lifetimes(")
    insert("    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1;",
           '    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1; if transfer_fingerprints { dbg_fingerprint(p,l,"begin"); }')
    insert("    l.settled_global_epoch = l.global_epoch; l.settled_global_refs",
           '    if transfer_fingerprints { dbg_fingerprint(p,l,"discovered"); }\n    l.settled_global_epoch = l.global_epoch; l.settled_global_refs')
    insert("    transfer_emit();", '    if transfer_fingerprints { dbg_fingerprint(p,l,"validated"); }\n    transfer_emit();')
    insert("        life_export_provenance(p, l);\n        if l.isl.enabled {",
           "        life_export_provenance(p, l);\n        if transfer_fingerprints { dbg_proofs(p); }\n        if l.isl.enabled {")
source.write_text(text)
