#!/usr/bin/env python3
"""Give inherited parsed nodes an immutable base and checked page views."""
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


base = Path(__file__).parent
pointers = '''static GS_INLINE unsigned char *g_ptr(GRef ref) { return (unsigned char *)(uintptr_t)ref; }
static GS_INLINE unsigned char *g_address(GRef ref) { if(__builtin_expect(!ref,0))g_panic("null reference");return (unsigned char *)(uintptr_t)ref; }'''
replace(pointers, (base / 'node-view.c').read_text())
# Whole-row and member writes use the same materializing view as scalar
# stores through a generic reference parameter.
for pattern, changed in (
        (r'(void g_store_(?:nn_)?\d+\(GRef p,\w+ v\)\{memcpy\()g_(?:ptr|address)\(p\)', r'\1g_checked_write(p)'),
        (r'\(\(g_t17\*\)g_(?:ptr|address)\(', r'((g_t17*)g_checked_write(')):
    text, count = re.subn(pattern, changed, text)
    assert count > 100, count
replace('''    return r.data + (size_t)i * (size_t)width;
}
static int64_t cell64''', '''    return g_ptr(g_ref(r.data + (size_t)i * (size_t)width));
}
static int64_t cell64''')
replace('''    memcpy(&result, array.data + (size_t)target * sizeof result, sizeof result);
    return result;
}

/* Trace the active functions''', '''    memcpy(&result, g_ptr(g_ref(array.data + (size_t)target * sizeof result)), sizeof result);
    return result;
}

/* Trace the active functions''')
replace('''            memcmp(owner_row(rows, block->row, rows.width), transfer_bytes(state, offset, bytes), bytes)))''', '''            g_checked_compare(g_ref(rows.data + block->row*block->width),
                              transfer_bytes(state, offset, bytes), bytes)))''')
replace('''        const uint8_t *patch = transfer_bytes(state, block->after_offset, bytes);
        if (block->source < 0) {
            memcpy(dest, patch, bytes);
        } else {
            SPARSE_REQUIRE(block->source < state->plan->input_count);
            const TransferBlock *source = &state->inputs[block->source];
            SPARSE_REQUIRE(transfer_block_bytes(source) == bytes);
            const uint8_t *live = state->receipt->bytes + source->source;
            for (size_t j = 0; j < bytes; ++j) dest[j] = live[j] ^ patch[j];
        }''', '''        const uint8_t *patch = transfer_bytes(state, block->after_offset, bytes);
        const uint8_t *live = NULL;
        if (block->source >= 0) {
            SPARSE_REQUIRE(block->source < state->plan->input_count);
            const TransferBlock *source = &state->inputs[block->source];
            SPARSE_REQUIRE(transfer_block_bytes(source) == bytes);
            live = state->receipt->bytes + source->source;
        }
        g_checked_patch(g_ref(dest), patch, live, bytes);''')
anchor = 'static void engine_launch(int64_t base, GRef p, GRef c) {'
replace(anchor, (base / 'window.c').read_text() + '\n' + anchor)
replace('''    if (getenv("GOOSE_ENGINE_TEMPLATE_COORDINATOR")) template_head_open();
    engine_join->launched = delta_ns();''', '''    if (getenv("GOOSE_ENGINE_TEMPLATE_COORDINATOR")) template_head_open();
    engine_checked_begin(p, c);
    engine_join->launched = delta_ns();''')
replace('''        engine_lane_reap();
        engine_lifetime_mark("reaped");''', '''        engine_lane_reap();
        engine_checked_commit();
        engine_lifetime_mark("reaped");''')
target.write_text(text)
