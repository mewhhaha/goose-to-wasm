#!/usr/bin/env python3
"""Map worker list-head defaults without touching every destination page."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static GS_NOINLINE __attribute__((cold)) GRef g_push_slot_slow('
replace(anchor, Path(__file__).with_name('head-template.c').read_text() + '\n' + anchor)
replace('''g_reserve(g_v52,3,-1,0,20,g_v61);
g_set_len(g_v52,3,-1,0,g_v61);
for(int64_t g_i62=g_v60;g_i62<g_v61;g_i62++){g_store_nn_162(g_element_unchecked(g_v52,3,-1,0,20,g_i62),g_clone_162(g_v56));}
g_set_len(g_v52,3,-1,0,g_v61);''', '''if (!template_head_extend(g_v52, g_v61)) {
g_reserve(g_v52,3,-1,0,20,g_v61);
g_set_len(g_v52,3,-1,0,g_v61);
for(int64_t g_i62=g_v60;g_i62<g_v61;g_i62++){g_store_nn_162(g_element_unchecked(g_v52,3,-1,0,20,g_i62),g_clone_162(g_v56));}
g_set_len(g_v52,3,-1,0,g_v61);
}''')
replace('''for(;;) {
g_t1515 g_v12=g_s8881;
g_t1462 g_v13=((const g_t180*)g_ptr(g_v12))->f45;''', '''const GRef head_template_ref = ((const g_t180*)g_ptr(g_s8881))->f45;
if (!template_head_extend(head_template_ref, g_s8882.f0 + 1))
for(;;) {
g_t1515 g_v12=g_s8881;
g_t1462 g_v13=((const g_t180*)g_ptr(g_v12))->f45;''')
replace('''    delta_child = 1;
    engine_side = 1;
    engine_split_pages(p, c);''', '''    delta_child = 1;
    engine_side = 1;
    template_head_open();
    engine_split_pages(p, c);''')
replace('''    tape->finish = delta_ns();
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    tape->user_us = engine_clock_us(usage.ru_utime) - transfer_worker_user;''', '''    tape->finish = delta_ns();
    if (template_head_fd >= 0)
        transfer_log("head-template", (int64_t)template_head_mapped, template_head_hits);
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    tape->user_us = engine_clock_us(usage.ru_utime) - transfer_worker_user;''')
output.write_text(text)
