#!/usr/bin/env python3
"""Profile the ordered checks inside Blot2's checkEngineBody call."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()
entry = ('G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,'
         'g_t1515 g_s9539,g_t5 g_s9540) {')
if text.count(entry) != 1:
    raise ValueError('check_function entry changed')
anchor = 'static bool probe_root_specialization(int64_t base, GRef p, GRef c,'
if text.count(anchor) != 1:
    raise ValueError('native probe insertion site changed')
text = text.replace(entry, '''static bool profile_engine_tree(int64_t base, GRef p, GRef c, int64_t fn);
static void profile_engine_check(int64_t g_base, g_t354 g_s9538, g_t1515 g_s9539, g_t5 g_s9540);
''' + entry + '''
    if (!profile_engine_tree(g_base, g_s9538, g_s9539, g_s9540))
        profile_engine_check(g_base, g_s9538, g_s9539, g_s9540);
}

static void profile_engine_check(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {''')
text = text.replace(anchor, r'''static enum { PROFILE_IDLE, PROFILE_ENGINE, PROFILE_DONE } profile_engine;
static int32_t profile_depth, profile_event;

static bool profile_engine_tree(int64_t base, GRef p, GRef c, int64_t fn) {
    if (profile_engine == PROFILE_DONE || fn < 0) return false;
    bool root = profile_engine == PROFILE_IDLE;
    if (root && (fn != 635069 || !getenv("GOOSE_PROFILE_ENGINE_TREE"))) return false;
    const g_t17 syntax = look_node((DeltaProgram *)g_address(p), fn);
    if ((syntax.f1 & 256) || syntax.f8 < 0) return false;
    if (root) profile_engine = PROFILE_ENGINE;
    int64_t old_specs = resume_spec_count(p, c);
    int64_t parent = ((const DeltaChecker *)g_address(c))->C_function_node;
    int32_t id = profile_event++, depth = profile_depth++;
    uint64_t began = delta_ns();
    profile_engine_check(base, p, c, fn);
    uint64_t elapsed = delta_ns() - began;
    --profile_depth;
    fprintf(stderr, "LIVE_ENGINE_TREE %" PRId32 " %" PRId32 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            id, depth, fn, parent, old_specs, resume_spec_count(p, c), elapsed);
    if (root) profile_engine = PROFILE_DONE;
    return true;
}

''' + anchor)
output.write_text(text)
