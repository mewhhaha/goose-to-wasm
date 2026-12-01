#!/usr/bin/env python3
"""Prepare private worker storage before the ordered checker cut."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('''    const uint8_t *source;
    uint8_t *pages;
} CheckoutExtent;''', '''    const uint8_t *source;
    uint8_t *pages;
    bool primed;
} CheckoutExtent;''')
replace('''    bool trace;
    pthread_t thread;
    int status;
} Checkout;''', '''    bool trace, primed;
    pthread_t thread;
    int status;
} Checkout;''')
anchor = 'static bool checkout_map_extent(Checkout *task, const GRegion *old, size_t slot,'
replace(anchor, Path(__file__).with_name('primed.c').read_text() + '\n' + anchor)
replace('''    uint8_t *view = gs_os_reserve(old->usable, reserved);
    if (!view) return false;''', '''    uint8_t *keep = NULL;
    uint8_t *view = task->primed ? late_prime_take(slot, old->usable, bytes, &keep)
                                 : gs_os_reserve(old->usable, reserved);
    if (!view) return false;''')
replace('''        (CheckoutExtent){.slot = slot, .bytes = bytes, .source = old->base};''', '''        (CheckoutExtent){.slot = slot, .bytes = bytes, .source = old->base,
                         .pages = keep, .primed = task->primed};''')
replace('''    if (pack && task->trace) return false;''', '''    if (pack && (task->trace || task->primed)) return false;''')
replace('''        if (extent->pages && mprotect(base, extent->bytes, PROT_NONE) != 0) return false;''', '''        if (!extent->primed && extent->pages && mprotect(base, extent->bytes, PROT_NONE) != 0)
            return false;''')
replace('''                if (mprotect(base + offset, length, PROT_READ | PROT_WRITE) != 0)
                    return false;''', '''                if (!extent->primed && mprotect(base + offset, length, PROT_READ | PROT_WRITE) != 0)
                    return false;''')
replace('''    late_page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(late_page && !(late_page & (late_page-1)));''', '''    late_page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(late_page && !(late_page & (late_page-1)));
    if (getenv("GOOSE_ENGINE_THREAD_PRIME")) {
        task->primed = late_prime_join();
        if (!task->primed || late_page != late_prime_image.page) {
            late_prime_dispose();
            return false;
        }
    }''')
replace('''    if (!checkout_headers(task, fields, sizeof fields / sizeof *fields) ||
        !late_plan(task) || !late_copy(task) ||
        pthread_create(&task->thread, NULL, late_check, task) != 0) {''', '''    const bool ready = checkout_headers(task, fields, sizeof fields / sizeof *fields) &&
                       (task->primed || late_plan(task));
    if (task->primed) late_prime_dispose();
    if (!ready || !late_copy(task) ||
        pthread_create(&task->thread, NULL, late_check, task) != 0) {''')
replace('''    engine_configure();
    if (!engine_signature && fn == engine_cut''', '''    engine_configure();
    if (fn == 177 && engine_cut == 1038700 && getenv("GOOSE_ENGINE_THREAD_PRIME")) late_prime();
    if (!engine_signature && fn == engine_cut''')
replace("    bool trace, primed;", "    bool trace, primed, unprimed_live;")
replace("""    uint8_t *view = task->primed ? late_prime_take(slot, old->usable, bytes, &keep)
                                 : gs_os_reserve(old->usable, reserved);
    if (!view) return false;""", """    uint8_t *view = task->primed && bytes ? late_prime_take(slot, old->usable, bytes, &keep) : NULL;
    if (!view) {
        if (task->primed && bytes) {
            task->unprimed_live = true;
            fprintf(stderr, "LIVE_ENGINE_LANE_IMAGE_PRIME_MISS %zu %zu %zu %zu\\n",
                    slot, bytes, old->usable, late_prime_image.usable);
        }
        view = gs_os_reserve(old->usable, reserved);
    }
    if (!view) return false;""")
replace(".pages = keep, .primed = task->primed", ".pages = keep, .primed = keep != NULL")
replace("""            if (!selected || selected->pages || !end || selected->bytes / late_page != end) {
                valid = false;
                break;
            }
            selected->pages = calloc(end, 1);
            SPARSE_REQUIRE(selected->pages);""", """            if (!selected || !end || selected->bytes / late_page != end) {
                valid = false;
                break;
            }
            if (!selected->primed) {
                if (selected->pages) { valid = false; break; }
                selected->pages = calloc(end, 1);
                SPARSE_REQUIRE(selected->pages);
            }""")
replace("            memset(selected->pages + first, 1, end-first);",
        "            if (!selected->primed) memset(selected->pages + first, 1, end-first);")
replace("(task->primed || late_plan(task));",
        "((task->primed && !task->unprimed_live) || late_plan(task));")
target.write_text(text)
