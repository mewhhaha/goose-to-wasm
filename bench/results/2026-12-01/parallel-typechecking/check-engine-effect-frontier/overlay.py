#!/usr/bin/env python3
"""Supply a finished callee's effects through the checker's ordinary reader."""
from pathlib import Path
import sys


base, out = map(Path, sys.argv[1:])
text = base.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old!r}')
    text = text.replace(old, new)


body = ('static void engine_lane_run_body(int64_t base, GRef p, GRef c, int64_t fn) {')
replace(body, '''static void effect_body_enter(int64_t fn, int64_t *saved);
static void effect_body_leave(GRef p, GRef c, int64_t fn, int64_t saved);
static void engine_lane_run_body_original(int64_t base, GRef p, GRef c, int64_t fn);
''' + body + '''
    int64_t saved;
    effect_body_enter(fn, &saved);
    engine_lane_run_body_original(base, p, c, fn);
    effect_body_leave(p, c, fn, saved);
}

static void engine_lane_run_body_original(int64_t base, GRef p, GRef c, int64_t fn) {''')
replace('''    owner_lengths(p, c, engine_join->lengths);
    g_cpool_shutdown();''', '''    owner_lengths(p, c, engine_join->lengths);
    effect_receipts_start();
    g_cpool_shutdown();''')
replace('''        engine_lane_reap();
        fprintf(stderr, "LIVE_ENGINE_LANE_WINDOW''', '''        engine_lane_reap();
        effect_receipts_finish();
        fprintf(stderr, "LIVE_ENGINE_LANE_WINDOW''')
replace('''static void ordered_apply_effects(int64_t g_base, GRef g_s8883, GRef g_s8884,''',
        '''static void effect_overlay_cursor(int64_t *head, int64_t *end);
static const g_t161 *effect_overlay_row(int64_t id);
static void ordered_apply_effects(int64_t g_base, GRef g_s8883, GRef g_s8884,''')
replace('''g_s18639=g_v122;
}
}else{
}
{
for(;;) {''', '''g_s18639=g_v122;
}
}else{
}
effect_overlay_cursor(&g_s18639, &g_s18638);
{
for(;;) {''')
start = text.index('GRef g_v134=g_element_at_nn(g_v132,3,-1,0,32,g_v133,0,')
end = text.index('g_s18640=g_v135;', start)
old = text[start:end]
assert old.endswith('g_t161 g_v135=g_load_nn_161(g_v134);\n')
new = '''const g_t161 *effect_override = effect_overlay_row(g_v133);
g_t161 g_v135;
if (effect_override) g_v135 = *effect_override;
else {
''' + old.replace('g_t161 g_v135=', 'g_v135=') + '}\n'
replace(old, new)
replace('''    int64_t call, callee;
} EffectCall;''', '''    int64_t call, callee;
    const g_t161 *overlay;
    size_t overlay_count;
} EffectCall;''')
anchor = 'static void trace_apply_effects(int64_t base, GRef p, GRef c, int64_t call,\n                                int64_t callee, GRef args) {'
replace(anchor, Path(__file__).with_name('receipts.c').read_text() + '\n' + anchor)
old = '''    if (!effect_active()) {
        ordered_apply_effects(base, p, c, call, callee, args);
        return;
    }
    const DeltaChecker'''
new = '''    g_t161 projected[EFFECT_MAX];
    const size_t projected_count = effect_project(p, c, callee, projected);
    if (!effect_active() && !projected_count && !effect_call) {
        ordered_apply_effects(base, p, c, call, callee, args);
        return;
    }
    const DeltaChecker'''
replace(old, new)
replace('''    EffectCall frame = {.parent = effect_call, .call = call, .callee = callee};''',
        '''    EffectCall frame = {.parent = effect_call, .call = call, .callee = callee,
                         .overlay = projected_count ? projected : NULL,
                         .overlay_count = projected_count};''')
out.write_text(text)
