#!/usr/bin/env python3
"""Move sparse page mapping setup to the checking thread."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = '''typedef struct {
    DeltaProgram program;
    DeltaChecker checker;
    GArray *headers;
    GRef *original_headers;'''
replace(anchor, '''typedef struct {
    uint8_t *dest;
    const uint8_t *source;
    size_t bytes, offset;
} CheckoutCopy;

''' + anchor)
replace('''    size_t extent_count, bytes, copied, field_count;
    int64_t base;''', '''    size_t extent_count, bytes, copied, field_count;
    CheckoutCopy *copies;
    size_t copy_count;
    int fd;
    int64_t base;''')
replace('''    free(task->extents);
    memset(task, 0, sizeof *task);''', '''    free(task->extents);
    free(task->copies);
    if (task->fd >= 0) SPARSE_REQUIRE(close(task->fd) == 0);
    memset(task, 0, sizeof *task);''')
a = text.index('static bool late_copy(Checkout *task) {')
b = text.index('static void late_log_pages(', a)
text = text[:a] + Path(__file__).with_name('packed.c').read_text() + '\n' + text[b:]
replace('''        late_return = &resume;
        engine_lane_check_worker(task->base, g_ref(&task->program), g_ref(&task->checker));''', '''        late_return = &resume;
        if (!late_worker_map(task)) siglongjmp(resume, 94);
        engine_lane_check_worker(task->base, g_ref(&task->program), g_ref(&task->checker));''')
replace('''    *task = (Checkout){.base = base, .trace = getenv("GOOSE_ENGINE_THREAD_TRACE") != NULL};''',
        '''    *task = (Checkout){.base = base, .fd = -1,
                       .trace = getenv("GOOSE_ENGINE_THREAD_TRACE") != NULL};''')
target.write_text(text)
