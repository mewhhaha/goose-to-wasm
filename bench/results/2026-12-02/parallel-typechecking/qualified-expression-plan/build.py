#!/usr/bin/env python3
"""Insert a read-only qualified-name experiment into a pinned native compiler."""
import argparse
import json
import re
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("names", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--token-only", action="store_true")
parser.add_argument("--trace-specializations", action="store_true")
args = parser.parse_args()
source = args.source.read_text()
ids = {r["name"]: r["id"] for r in json.loads(args.names.read_text())["function_names"]
       if r["source"].endswith("/checker.goose") or r["source"] == "selfhost/checker.goose"}


def insert(function, transform):
    global source
    pattern = rf"^G_L{ids[function]} [^\n]+\{{\n"
    [match] = re.finditer(pattern, source, re.MULTILINE)
    end = source.index("\n#endif", match.end())
    source = source[:match.start()] + transform(source[match.start():end]) + source[end:]


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def hook_prepare(body):
    header, rest = body.split("\n", 1)
    prep = "\nqual_prepare(g_base, g_s9321, g_s9322);\n"
    if not args.token_only:
        prep += "compact_prepare(g_base, g_s9321, g_s9322);\n"
    return header + prep + rest


def hook_lookup(body):
    at = "g_s15866=g_v123;\n"
    assert f"g_fn{ids['check_lookup_name']}(" in body
    if not args.token_only:
        before = "g_t5 g_v117=(g_t5)UINT64_C(18446744073709551615);"
        body = replace_once(body, before, """if (compact_table) {
    g_t5 answer;
    if (compact_use(g_base, g_s8057, g_s8058, g_s15838, g_s15864, g_s15865, g_s8060, &answer))
        return answer;
}
""" + before)
    return replace_once(body, at, at + """if (qual_plan) {
    g_t5 answer;
    if (qual_use(g_base, g_s8057, g_s8058, g_s15838, g_s15864, g_v123, g_s8060, &answer))
        return answer;
}
""")


def hook_finish(body):
    finish = "g_return:;\nqual_finish();"
    if not args.token_only:
        finish += "\ncompact_finish();"
    if args.trace_specializations:
        finish += """
fprintf(stderr, "QUAL_SPEC %zu %016llx\\n", qual_spec_count, (unsigned long long)qual_spec_hash);
qual_spec_count = 0;
qual_spec_hash = UINT64_C(14695981039346656037);"""
    return replace_once(body, "g_return:;", finish)


def hook_declare(body):
    header, rest = body.split("\n", 1)
    return header + """
if (compact_table && (!compact_local_namespace || !compact_root_namespace_changed)) {
    const g_t29 *program = (const g_t29 *)g_ptr(g_s8076);
    const g_t17 *nodes = (const g_t17 *)((const GArray *)g_ptr(program->f4))->data;
    if (nodes[g_s8078].f2 == 2 && nodes[g_s8078].f11 < 0) {
        if (g_s8079 == 0) compact_root_namespace_changed = true;
        if (g_s8079 > 0) compact_local_namespace = true;
    }
}
""" + rest


variants = ("qualified.c",) if args.token_only else ("qualified.c", "compact.c")
helper = "\n".join(Path(__file__).with_name(name).read_text() for name in variants)
if args.trace_specializations:
    helper += """
static size_t qual_spec_count;
static uint64_t qual_spec_hash = UINT64_C(14695981039346656037);
"""
for name in ("check_lookup_namespace", "check_lookup_scope", "check_global_value"):
    helper = helper.replace(f"CALL_{name}", f"g_fn{ids[name]}")
pool_thunks = source.index("static void g_cpool_thunk_")
source = source[:pool_thunks] + helper + "\n" + source[pool_thunks:]
insert("check_prepare_fields", hook_prepare)
insert("check_lookup_name", hook_lookup)
if not args.token_only:
    insert("check_declare", hook_declare)
if args.trace_specializations:
    def hook_spec(body):
        header, rest = body.split("\n", 1)
        return header + """
uint64_t key[] = {g_s7971.f0, g_s7971.f1, g_s7971.f2, g_s7971.f3, g_s7971.f4};
for (size_t i = 0; i < sizeof key / sizeof key[0]; ++i)
    qual_spec_hash = (qual_spec_hash ^ key[i]) * UINT64_C(1099511628211);
++qual_spec_count;
""" + rest
    insert("check_add_specialization", hook_spec)
insert("check_program_types", hook_finish)
args.output.write_text(source)
