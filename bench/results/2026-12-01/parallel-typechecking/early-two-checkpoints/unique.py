#!/usr/bin/env python3
"""Keep empty recursive checker entries out of allocation matching."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '''static size_t active_choices(const OwnedTape *t, int64_t nodes, OwnedChoice *out) {
    size_t n = 0;
    for (int i = 0; i < t->count; i++) {
        const OwnedEvent *e = &t->events[i];
        if (e->category < 0) continue;'''
replacement = '''static bool owner_allocates(const OwnedEvent *event) {
    for (int i = 0; i < O_COUNT; i++)
        if (event->begin[i] != event->end[i]) return true;
    return false;
}

static size_t active_choices(const OwnedTape *t, int64_t nodes, OwnedChoice *out) {
    size_t n = 0;
    const bool omit_empty = getenv("GOOSE_NATIVE_EARLY_EMPTY_EVENTS") != NULL;
    for (int i = 0; i < t->count; i++) {
        const OwnedEvent *e = &t->events[i];
        if (e->category < 0 || (omit_empty && e->category == 1 && !owner_allocates(e))) continue;'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
