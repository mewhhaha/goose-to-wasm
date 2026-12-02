#!/usr/bin/env python3
"""Profile lifetime analysis at the handoff from the four-checkpoint native probe."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--stage", choices=("handoff", "promotion", "scratch", "fresh"), default="scratch")
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


handoff = "g_s20070=g_v32;"
replace(handoff, handoff + """
post_check_handoff(g_s9653, &g_s15810, &g_s15811, &g_s15812, &g_s15813);
PostSample post_total = post_sample();
""")
end = "g_v177=g_fn45571(g_base+4);"
replace(end, 'post_phase("total", post_total);\n' + end)

signature = ("G_L341649 g_t5 g_fn341649(int64_t g_base,g_t354 g_s7628,"
             "g_t748 g_s7629,g_t748 g_s7630,g_t748 g_s7631,g_t628 g_s7632,"
             "g_t1 g_s7633,g_t1 g_s7634,g_t323 g_s7635,g_t321 g_s7636,g_t333 g_s7637) {")
start = source.index(signature)
limit = source.index("\n#endif", start)
attempt = source[start:limit]
source = source[:start] + source[limit:]
for phase, call in {
    "prepare_nodes": "g_v2371=g_fn297320(g_base+243,g_v2366,g_v2367,g_v2368,g_v2369,g_v2370);",
    "prepare_bodies": "g_fn301923(g_base+243,g_v2488,g_v2489,g_v2491,g_v2492);",
    "discover": "g_v2842=g_fn276273(g_base+247,g_v2837,g_v2838,g_v2840,g_v2841);",
    "validate": "g_v3046=g_fn276273(g_base+247,g_v3041,g_v3042,g_v3044,g_v3045);",
    "export": "g_fn272949(g_base+247,g_v3104,g_v3105);",
}.items():
    assert attempt.count(call) == 1, call
    attempt = attempt.replace(call, f"""
PostSample post_{phase} = post_sample();
{call}
post_phase("{phase}", post_{phase});
""")
entry_mark = """
PostSample post_attempt = post_sample();
if (post_profile) fprintf(stderr, "LIVE_POST_ATTEMPT %d %d\\n", g_s7633, g_s7634);
"""
exit_mark = 'g_return:;\npost_phase("attempt", post_attempt);'
if args.stage in {"scratch", "fresh"}:
    entry_mark += 'post_scratch(g_base, "enter");\n'
    exit_mark += '\npost_scratch(g_base, "leave");'
if args.stage == "fresh":
    entry_mark += """GWatermark post_fresh_marks[4];
if (post_fresh_enabled) g_mark_regions(g_region_count - 4, 4, post_fresh_marks);
"""
    exit_mark += "\nif (post_fresh_enabled) g_restore_regions(g_region_count - 4, 4, post_fresh_marks);"
    for lane, (kind, local, slot) in enumerate(((757, 20563, 4), (761, 20564, 5),
                                                (759, 20565, 6), (783, 20576, 17))):
        old = f"g_init_{kind}(g_ref(&g_s{local}),g_base+{slot});"
        assert attempt.count(old) == 1, old
        attempt = attempt.replace(old, f"g_init_{kind}(g_ref(&g_s{local}),"
                                       f"post_fresh_slot(g_base + {slot}, {lane}));")
attempt = attempt.replace(signature, signature + entry_mark)
assert attempt.count("g_return:;") == 1
attempt = attempt.replace("g_return:;", exit_mark)
source = source[:start] + attempt + source[start:]

profile = Path(__file__).with_name("profile.c").read_text()
if args.stage not in {"scratch", "fresh"}:
    profile = (profile[:profile.index("static void post_scratch")] +
               profile[profile.index("static void post_check_handoff"):])
if args.stage == "handoff":
    profile = (profile[:profile.index("static void post_promote")] +
               profile[profile.index("static void post_check_handoff"):])
    profile = profile.replace('    const char *promote = getenv("GOOSE_POSTCHECK_PROMOTE");\n', "")
    profile = profile.replace("!digest && !layout && !promote", "!digest && !layout")
    profile = (profile[:profile.index("    if (promote) {")] +
               profile[profile.index("    if (layout) post_layout"):])
if args.stage == "fresh":
    replace("g_runtime_start(g_argc,g_argv,382,382);", "g_runtime_start(g_argc,g_argv,386,382);")
    profile = profile.replace("static void post_scratch(int64_t base", """
static GS_TLS int post_fresh_enabled;

static int64_t post_fresh_slot(int64_t old_slot, size_t lane) {
    return post_fresh_enabled ? g_region_count - 4 + (int64_t)lane : old_slot;
}

static void post_scratch(int64_t base""")
    profile = profile.replace("g_region_slot(base + slots[i].slot)",
                              "g_region_slot(post_fresh_slot(base + slots[i].slot, i))")
    profile = profile.replace('{"failures", 16}', '{"effects", 17}')
    profile = profile.replace('    post_profile = getenv("GOOSE_POSTCHECK_PROFILE") != NULL;',
                              '    post_profile = getenv("GOOSE_POSTCHECK_PROFILE") != NULL;\n'
                              '    post_fresh_enabled = getenv("GOOSE_POSTCHECK_SCRATCH_FRESH") != NULL;')
elif args.stage == "scratch":
    # Retain the label in the original capture. Slot 16 is the failure list.
    profile = profile.replace('{"failures", 16}', '{"effects", 16}')
# Keep the helpers after the generated type declarations and before their calls.
anchor = signature[:-2] + ";"
replace(anchor, profile + "\n" + anchor)
args.output.write_text(source)
