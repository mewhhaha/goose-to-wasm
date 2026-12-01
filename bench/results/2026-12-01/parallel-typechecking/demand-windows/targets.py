#!/usr/bin/env python3
"""Compare different ordered demand boundaries with the direct worker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


point = "enum { BUILD_ORDERED_CALL = 1038519, BUILD_ORDERED_BODY = 1034809 };"
replace(point, """enum { BUILD_ORDERED_CALL = 1038519, BUILD_ORDERED_BODY = 1034809 };
static int64_t direct_demand_call = BUILD_ORDERED_CALL, direct_demand_body = BUILD_ORDERED_BODY;
static int64_t direct_prerequisites[16];
static size_t direct_prerequisite_count;

static int64_t demand_call(void) {
    return direct_build_mode ? direct_demand_call : BUILD_ORDERED_CALL;
}

static int64_t demand_body(void) {
    return direct_build_mode ? direct_demand_body : BUILD_ORDERED_BODY;
}""")
# All body sites select the direct target when the direct path is enabled.
for old, new in [
    ("== BUILD_ORDERED_BODY && cell64(row", "== demand_body() && cell64(row"),
    ("look_node((DeltaProgram *)g_address(p), BUILD_ORDERED_BODY)", "look_node((DeltaProgram *)g_address(p), demand_body())"),
    ("look_check(base, p, c, BUILD_ORDERED_BODY, check, &work)", "look_check(base, p, c, demand_body(), check, &work)"),
    ("BUILD_ORDERED_BODY >= nodes.len", "direct_demand_body >= nodes.len"),
    ("call >= 0 && call != BUILD_ORDERED_CALL", "call >= 0 && call != direct_demand_call"),
    ("call != BUILD_ORDERED_CALL) {", "call != direct_demand_call) {"),
    ("node == BUILD_ORDERED_CALL && target == BUILD_ORDERED_BODY", "node == demand_call() && target == demand_body()"),
]:
    assert old in source, old
    source = source.replace(old, new)

# Availability also serves the no-worker boundary survey.
before = "static bool direct_body_available(GRef p) {"
part = source.index(before)
end = source.index("\n}", part)
source = source[:part] + source[part:end].replace("demand_body()", "direct_demand_body") + source[end:]
point = "static void setup_direct_build(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("targets.c").read_text() + "\n" + point)
point = '    direct_trace_cuts = getenv("GOOSE_NATIVE_DIRECT_CUTS") != NULL;'
replace(point, point + "\n    direct_configure_demand();")
point = "    look_check(base, p, c, demand_body(), check, &work);"
replace(point, """    if (direct_build_mode && direct_prerequisite_count) {
        const uint64_t start = delta_ns();
        for (size_t i = 0; i < direct_prerequisite_count; ++i) {
            LookWork dependency = {0};
            look_check(base, p, c, direct_prerequisites[i], check, &dependency);
        }
        fprintf(stderr, "LIVE_DIRECT_PREREQUISITES %zu %" PRIu64 "\\n",
                direct_prerequisite_count, delta_ns() - start);
    }
""" + point)
args.output.write_text(source)
