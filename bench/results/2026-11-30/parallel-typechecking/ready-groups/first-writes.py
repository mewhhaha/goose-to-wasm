#!/usr/bin/env python3
"""Preserve proven first writes from the ordered side of a worker merge."""
import argparse
from pathlib import Path
import re

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


start = s.index('static void live_builtin_aliases(')
end = s.index('} TypeCandidate;', start)
block = s[start:end]
marker = '    if (!delta->count)\n        return;'
assert block.count(marker) == 1
s = s[:start] + block.replace(marker, '    if (!delta->count && delta->worker_len == prefix) return;') + s[end:]
replace('    OwnerRows slots = owner_table(p, c, tab);',
        '''    OwnerRows slots = owner_table(p, c, tab);
    LiveAppends local_slots = live_appends(tab);
    int64_t prefix = local_slots.first;
    int64_t shared_slots = slots.len < delta->worker_len ? slots.len : delta->worker_len;''')
replace('''    SPARSE_REQUIRE(delta->width == 8 && delta->worker_len == slots.len);
    SPARSE_REQUIRE((size_t)delta->count * 20 == delta->appended - delta->mutations);
    for (int64_t i = 0; i < delta->count; i++, data += 20) {
        uint32_t slot;
        memcpy(&slot, data, sizeof slot);
        int64_t a = cell64(data, 12), b = cell64(owner_row(slots, slot, 8), 0);''',
        '''    SPARSE_REQUIRE(delta->width == 8 && slots.len >= prefix);
    SPARSE_REQUIRE((size_t)delta->count * 20 == delta->appended - delta->mutations);
    for (int64_t i = -delta->count; i < shared_slots - prefix; ++i) {
        int64_t slot, a;
        if (i < 0) {
            slot = (uint32_t)cell32(data, 0);
            a = cell64(data, 12);
            data += 20;
        } else {
            slot = i + prefix;
            a = cell64(live_append(local_slots, slot), 0);
        }
        int64_t b = cell64(owner_row(slots, slot, 8), 0);''')
replace('"LIVE_BUILTIN_TYPE %" PRIu32', '"LIVE_BUILTIN_TYPE %" PRId64')
# Both sides can grow the builtin ID vector beyond the old maximum.
replace('''    } else if (domain < 0) {
        SPARSE_REQUIRE(prefix == d->worker_len && size == prefix);
    }
    StateRows out = state_size(table, (int64_t)width, size);''', '''    } else if (table == T_P_builtin_symbols) {
        if (d->worker_len > size) size = d->worker_len;
    } else if (domain < 0) {
        SPARSE_REQUIRE(prefix == d->worker_len && size == prefix);
    }
    StateRows out = state_size(table, (int64_t)width, size);''')
replace('''        int64_t slot = by >= 0 ? indexed_slot(table, by, i) : live_node_id(domain, i);''',
        '''        int64_t slot = table == T_P_builtin_symbols ? i :
                       by >= 0 ? indexed_slot(table, by, i) : live_node_id(domain, i);
        if (table == T_P_builtin_symbols) {
            int64_t value = live_node_id(O_SYMBOLS, cell64(log, 0));
            if (i < prior) {
                int64_t old = cell64(out.data, (size_t)i * width);
                SPARSE_REQUIRE(old < 0 || value < 0 || old == value);
                if (old >= 0) continue;
            }
            live_set_word(out.data, (size_t)i * width, value);
            continue;
        }''')
# Keep the earlier writer if both sides record one, with no literal or
# nonnegative dependence on this variable in either version.
mark = '''                if (memcmp(target + at, old + at, field) && memcmp(target + at, changed + at, field)) {
                    fprintf(stderr, "LIVE_STATE_CONFLICT'''
replace(mark, '''                if (table == T_C_variables && at == 36 && cell64(old, at) < 0 &&
                    cell64(target, at) >= 0 && cell64(changed, at) >= 0 &&
                    cell64(target, 28) < 0 && cell64(changed, 28) < 0 &&
                    cell64(target, 52) < 0 && cell64(changed, 52) < 0)
                    goto next_field;
''' + mark)
mark = '''            at += field;
        }
    }
    SPARSE_REQUIRE(log == end);'''
replace(mark, '''        next_field:
            at += field;
        }
    }
    SPARSE_REQUIRE(log == end);''')
# Name changed scalar fields if the worker context cannot be carried.
mark = '''    SPARSE_REQUIRE(!memcmp(&worker_p, &sparse_p, sizeof worker_p) &&
                   !memcmp(&worker_c, &sparse_c, sizeof worker_c));'''
labels = []
for kind, stem in [('Program', 'p'), ('Checker', 'c')]:
    macros = re.findall(r'^#define ' + stem.upper() + r'_(\w+) (f\d+)$', s, re.M)
    markers = {raw: name for name, raw in macros}
    t = re.search(r'typedef struct(?: __attribute__\(\(packed\)\))? \{([^{}]+)\} Delta'+kind+r';', s)
    if not t:
        # The generated layout aliases the value behind the corresponding GRef type.
        t = re.search(r'typedef (\w+) Delta'+kind+r';', s)
        assert t, kind
        t = re.search(r'typedef struct(?: __attribute__\(\(packed\)\))? \{([^{}]+)\} '+t[1]+r';', s)
    assert t, kind
    # Only report offsets here. The prior program/checker also uses this layout.
    for off in re.findall(r'\b(f\d+)\s*(?:\[\d+\])?;', t[1]):
        label = markers.get(off, off)
        labels.append(f'    REPORT({stem}, {off}, "{kind}.{label}");')
assert labels
report = '''#define REPORT(k, f, label) \\
    do { if (memcmp(&worker_##k.f, &sparse_##k.f, sizeof worker_##k.f)) \\
        fprintf(stderr, "LIVE_SCALAR_FIELD %s %zu\\n", label, \\
                (size_t)((uint8_t *)&worker_##k.f - (uint8_t *)&worker_##k)); } while (0)
''' + '\n'.join(labels) + '''
#undef REPORT
'''
replace(mark, report + mark)
args.output.write_text(s)
