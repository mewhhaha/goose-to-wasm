#!/usr/bin/env python3
"""Read live allocation cursors from the C headers at the frame hook."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('input', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'G_L96219 g_t0 g_fn96219(int64_t g_base,g_t354 g_s8793,g_t1515 g_s8794,g_t5 g_s8795,g_t5 g_s8796) {'
replace(point, 'static int native_owner_frame_fast(int64_t tag, int64_t fn);\n' + point +
        '\nif (native_owner_frame_fast(g_s8795, g_s8796)) return;')
point = 'static uint64_t owned_start;'
replace(point, point + '''
static bool owner_direct;
static const uint8_t *owner_cursors[O_COUNT];
''')
point = '    owner_lengths(p, c, owned->base);'
replace(point, point + '''
    owner_direct = getenv("GOOSE_NATIVE_TRACE_DIRECT") != NULL;
    if (owner_direct) {
        for (int i = 0; i < O_COUNT; i++) {
            owner_cursors[i] = i == O_FLOW ?
                (const uint8_t *)&OWN_FLOW_CLOCK((DeltaChecker *)g_address(c)) :
                (const uint8_t *)g_address(delta_ref(g_address(p), g_address(c), own_table[i])) +
                    offsetof(GArray, len);
        }
    }
''')
point = 'static void native_owner_site('
replace(point, '''
static int native_owner_frame_fast(int64_t tag, int64_t fn) {
    if (!owner_direct || owned_side < 0) return false;
    int64_t lengths[O_COUNT];
    for (int i = 0; i < O_COUNT; i++) {
        memcpy(&lengths[i], owner_cursors[i], sizeof lengths[i]);
    }
    lengths[O_FLOW]++;
    native_owner_event(tag, fn, lengths);
    return true;
}
''' + point)
if 'owned_start = delta_ns();' not in source:
    raise ValueError('ownership hook missing')
args.output.write_text(source)
