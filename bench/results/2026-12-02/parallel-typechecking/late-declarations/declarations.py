#!/usr/bin/env python3
"""Extend the earlier summary receipt with detached late declarations."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("""    int64_t name, type, node, slot, flags, owner;
} FrontierSymbol;""",
        """    int64_t name, type, node, slot, flags, owner;
    uint8_t snapshot[112];
    bool detached;
} FrontierSymbol;""")
replace("static bool frontier_resolve_late;", "static bool frontier_resolve_late, frontier_declare_late;")
replace("""    return (FrontierSymbol){id, -1, cell64(row, 0), cell64(row, 8), cell64(row, 16),
                            cell64(row, 32), cell64(row, 40), cell64(row, 56)};""",
        """    FrontierSymbol result = {
        .ordered = id, .local = -1,
        .name = cell64(row, 0), .type = cell64(row, 8), .node = cell64(row, 16),
        .slot = cell64(row, 32), .flags = cell64(row, 40), .owner = cell64(row, 56),
    };
    memcpy(result.snapshot, row, 112);
    return result;""")
replace('    frontier_resolve_late = getenv("GOOSE_EARLY_FRONTIER_RESOLVE") != NULL;',
        '''    frontier_declare_late = getenv("GOOSE_EARLY_FRONTIER_DECLARE") != NULL;
    frontier_resolve_late = frontier_declare_late || getenv("GOOSE_EARLY_FRONTIER_RESOLVE") != NULL;''')
anchor = "static bool frontier_local_symbols(FrontierList *list, GRef p, GRef c, int64_t fn) {"
replace(anchor, Path(__file__).with_name('declarations.c').read_text() + '\n' + anchor)
replace("""        if (match < 0) return false;
        key->local = match;""",
        """        if (match < 0) {
            if (!frontier_can_declare(key)) {
                fprintf(stderr, "LIVE_FRONTIER_DECLARE_UNSUPPORTED %" PRId64
                        " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                        key->ordered, cell64(key->snapshot, 80), cell64(key->snapshot, 96),
                        cell64(key->snapshot, 104));
                return false;
            }
            key->detached = true;
        } else {
            for (size_t j = 0; j < frontier_materialized_count; ++j) {
                const FrontierSymbol *known = frontier_materialized[j];
                if (known->local != match) continue;
                if (known->ordered != key->ordered ||
                    memcmp(known->snapshot, key->snapshot, 112)) return false;
                key->detached = true;
                break;
            }
        }
        key->local = match;""")
replace("""    for (size_t i = 0; i < FRONTIER_LISTS; ++i)
        frontier_install_list""",
        """    for (size_t i = 0; i < FRONTIER_LISTS; ++i)
        frontier_declare_symbols(&record->lists[i], p, c);
    for (size_t i = 0; i < FRONTIER_LISTS; ++i)
        frontier_install_list""")
replace("""            for (size_t i = 0; i < list->copied_count; ++i) {""",
        """            for (size_t i = 0; i < list->late_count; ++i)
                if (!frontier_alias_declaration(&list->late[i])) return false;
            for (size_t i = 0; i < list->copied_count; ++i) {""")
output.write_text(value)
