#!/usr/bin/env python3
"""Keep the inherited node's list links in the same private view as its checked fields."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('    g_t4 type, symbol, scope;\n} DenseAttributes;',
        '''    g_t4 type, symbol, scope;
    g_t4 first, last, next;
} DenseAttributes;
_Static_assert(offsetof(g_t17, f4) == 24 && offsetof(g_t17, f5) == 28 &&
               offsetof(g_t17, f6) == 32 && offsetof(DenseAttributes, first) == 20 &&
               offsetof(DenseAttributes, next) == 28 && sizeof(DenseAttributes) == 32,
               "frozen private link layout");''')
replace('        value.f12 = attributes->scope;',
        '''        value.f12 = attributes->scope;
        value.f4 = attributes->first;
        value.f5 = attributes->last;
        value.f6 = attributes->next;''')
replace('    dense_attributes[offset >> 6] = (DenseAttributes){value.f1, value.f10, value.f11, value.f12};',
        '''    dense_attributes[offset >> 6] = (DenseAttributes){value.f1, value.f10, value.f11, value.f12,
                                                       value.f4, value.f5, value.f6};''')
replace('    if (memcmp(address + 16, syntax + 16, 32)) memcpy(address + 16, syntax + 16, 32);',
        '''    if (memcmp(address + 16, syntax + 16, 8)) memcpy(address + 16, syntax + 16, 8);
    if (memcmp(address + 36, syntax + 36, 12)) memcpy(address + 36, syntax + 36, 12);''')
replace('    if (offset >= 48 && offset + width <= 60) return (int)offset - 40;',
        '''    if (offset >= 48 && offset + width <= 60) return (int)offset - 40;
    if (offset >= 24 && offset + width <= 36) return (int)offset - 4;''')
replace('    return (offset < 16 && offset + width > 8) || (offset < 60 && offset + width > 48);',
        '''    return (offset < 16 && offset + width > 8) || (offset < 60 && offset + width > 48) ||
           (offset < 36 && offset + width > 24);''')

# The packet's owner keys also walk argument and formal lists after the
# worker stops. Resolve their links from the same view as the checker.
for row, field, target_local in (('node', 'next', 'argument'), ('slot', 'next', 'formal'),
                                 ('param', 'next', 'formal'), ('n', 'first', 'int64_t formal')):
    offset = 24 if field == 'first' else 32
    anchor = f'{target_local} = first_cell32({row}, {offset});'
    # The repeated forms occur in the separate later worker or the sibling
    # reader. Only the first_worker type-key code runs with this view active.
    start = value.index('static void first_type_identity(')
    end = value.index('static const first_OwnerKey *first_find_owner_key', start)
    part = value[start:end]
    assert part.count(anchor) == 1, anchor
    replacement = (f'{target_local} = first_cell32(dense_field((uint8_t *){row}, {offset}, '
                   f'offsetof(DenseAttributes, {field})), 0);')
    value = value[:start] + part.replace(anchor, replacement) + value[end:]

replace('            dense_attributes[i] = (DenseAttributes){rows[i].f1, rows[i].f10, rows[i].f11, rows[i].f12};',
        '''            dense_attributes[i] = (DenseAttributes){rows[i].f1, rows[i].f10, rows[i].f11, rows[i].f12,
                                                    rows[i].f4, rows[i].f5, rows[i].f6};''')
replace('    return row->f1 == other->f1 && row->f10 == other->f10 && row->f11 == other->f11 && row->f12 == other->f12;',
        '''    return row->f1 == other->f1 && row->f10 == other->f10 && row->f11 == other->f11 &&
           row->f12 == other->f12 && row->f4 == other->f4 && row->f5 == other->f5 && row->f6 == other->f6;''')
replace('                              raw->f11 != fields->symbol || raw->f12 != fields->scope;',
        '''                              raw->f11 != fields->symbol || raw->f12 != fields->scope ||
                              raw->f4 != fields->first || raw->f5 != fields->last || raw->f6 != fields->next;''')
replace('            result.f12 = fields->scope;',
        '''            result.f12 = fields->scope;
            result.f4 = fields->first;
            result.f5 = fields->last;
            result.f6 = fields->next;''')
replace('                row->f11 == attributes->symbol && row->f12 == attributes->scope) continue;',
        '''                row->f11 == attributes->symbol && row->f12 == attributes->scope &&
                row->f4 == attributes->first && row->f5 == attributes->last && row->f6 == attributes->next) continue;''')
replace('            row->f12 = attributes->scope;',
        '''            row->f12 = attributes->scope;
            row->f4 = attributes->first;
            row->f5 = attributes->last;
            row->f6 = attributes->next;''')
target.write_text(value)
