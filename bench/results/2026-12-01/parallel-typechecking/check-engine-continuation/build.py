#!/usr/bin/env python3
"""Add a two-way native continuation to the frozen Blot2 checker probe."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old!r}')
    text = text.replace(old, new)


entry = ('G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,'
         'g_t1515 g_s9539,g_t5 g_s9540) {')
replace(entry, '''static bool resume_engine(int64_t base, GRef p, GRef c, int64_t fn);
''' + entry + '''
if (g_s9540 == 632173 && resume_engine(g_base, g_s9538, g_s9539, g_s9540)) return;''')
call = ('G_L107284 g_t5 g_fn107284(int64_t g_base,g_t354 g_s8957,'
        'g_t1515 g_s8958,g_t5 g_s8959,g_t5 g_s8960) {')
replace(call, '''static bool resume_ordered_call(int64_t base, GRef p, GRef c, int64_t node,
                                int64_t expected, int64_t *result);
static bool resume_trace_call(GRef c);
static void resume_trace_return(GRef p, GRef c, int64_t node, int64_t old_specs, uint64_t began);
static int64_t resume_spec_count(GRef p, GRef c);
static uint64_t delta_ns(void);
static g_t5 resume_call_body(int64_t g_base, g_t354 g_s8957, g_t1515 g_s8958,
                             g_t5 g_s8959, g_t5 g_s8960);
''' + call + '''
    int64_t resumed_type;
    if (resume_ordered_call(g_base, g_s8957, g_s8958, g_s8959, g_s8960, &resumed_type))
        return resumed_type;
    if (!resume_trace_call(g_s8958))
        return resume_call_body(g_base, g_s8957, g_s8958, g_s8959, g_s8960);
    int64_t old_specs = resume_spec_count(g_s8957, g_s8958);
    uint64_t began = delta_ns();
    int64_t result = resume_call_body(g_base, g_s8957, g_s8958, g_s8959, g_s8960);
    resume_trace_return(g_s8957, g_s8958, g_s8959, old_specs, began);
    return result;
}

static g_t5 resume_call_body(int64_t g_base,g_t354 g_s8957,g_t1515 g_s8958,
                             g_t5 g_s8959,g_t5 g_s8960) {''')
anchor = 'static bool probe_root_specialization(int64_t base, GRef p, GRef c,'
replace(anchor, Path(__file__).with_name('resume.c').read_text() + '\n' + anchor)
output.write_text(text)
