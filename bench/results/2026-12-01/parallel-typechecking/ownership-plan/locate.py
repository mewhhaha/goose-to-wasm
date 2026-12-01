#!/usr/bin/env python3
"""Locate the first allocation made between successive anchored ID differences."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


point = "static void compare_allocation_plan(GRef p, GRef c) {"
replace(
    point,
    """static bool build_read_worker_row(int table, int64_t id, unsigned char *out, size_t width) {
    const unsigned char *packet = (const unsigned char *)build_packet;
    const uint64_t length = build_packet->size;
    size_t cursor = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    for (int i = 0; i <= table; ++i) {
        DeltaTable header;
        if (cursor > length || length - cursor < sizeof header) return false;
        memcpy(&header, packet + cursor, sizeof header);
        cursor += sizeof header;
        if (i == table && (id < build_meta->cut[table] || id >= header.count ||
                           header.width != (int64_t)width || width > 256))
            return false;
        size_t copied = 0;
        uint64_t first = (uint64_t)id * width, end = first + width;
        for (uint64_t r = 0; r < header.ranges; ++r) {
            DeltaRange record;
            if (length - cursor < sizeof record) return false;
            memcpy(&record, packet + cursor, sizeof record);
            cursor += sizeof record;
            if (record.size > length - cursor || record.offset > UINT64_MAX - record.size)
                return false;
            if (i == table) {
                uint64_t lo = first > record.offset ? first : record.offset;
                uint64_t hi = end < record.offset + record.size ? end : record.offset + record.size;
                if (lo < hi) {
                    if (lo != first + copied) return false;
                    memcpy(out + copied, packet + cursor + lo - record.offset, hi - lo);
                    copied += hi - lo;
                    if (copied == width) return true;
                }
            }
            cursor += record.size;
        }
        if (i != table) continue;
        const BodyTail *file = &build_meta->tails[table];
        if (!header.shared_tail || first + copied < file->first ||
            end > file->first + header.shared_tail) return false;
        const off_t offset = (off_t)(file->offset + first + copied - file->first);
        return delta_pread(delta_prepared_tail_fd, out + copied, width - copied, offset) != 0;
    }
    return false;
}

static const OwnedEvent *build_row_owner(int domain, int64_t node) {
    const OwnedTape *tape = &build_journal->branch;
    for (int32_t i = tape->count; i > 0; --i) {
        const OwnedEvent *event = &tape->events[i - 1];
        if (event->category >= 0 && node >= event->begin[domain] && node < event->end[domain])
            return event;
    }
    return NULL;
}

static void report_allocation_offset(int domain, int64_t before, int64_t at,
                                     int64_t predicted, int64_t actual) {
    const OwnedEvent *event = build_row_owner(domain, at);
    fprintf(stderr, "LIVE_BUILD_ALLOC_SHIFT %d %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\\n", domain, before, at,
            predicted, actual, event ? event->category : -1, event ? event->function : -1);
    const int64_t start = before + 1 > at - 24 ? before + 1 : at - 24;
    if (domain == O_NODES) {
        for (int64_t i = start; i <= at; ++i) {
            unsigned char row[64];
            if (!build_read_worker_row(T_P_nodes, i, row, sizeof row)) continue;
            const OwnedEvent *owner = build_row_owner(domain, i);
            fprintf(stderr, "LIVE_BUILD_ALLOC_ROW %d %" PRId64 " %" PRId32 " %" PRId32
                    " %" PRId32 " %" PRId64 " %" PRId64 "\\n", domain, i,
                    cell32(row, 16), cell32(row, 20), cell32(row, 48),
                    owner ? owner->category : -1, owner ? owner->function : -1);
        }
    }
}

""" + point,
)
replace(
    """        size_t equal = 0, wrong = 0;
        if (oracle->forward) {
            for (int64_t at = plan->cut; at < plan->end; ++at) {
                int64_t id = oracle->forward[at - oracle->cut];
                if (id < 0) continue;
                if (id == plan->forward[at - plan->cut]) equal++;
                else wrong++;
            }
        }""",
    """        size_t equal = 0, wrong = 0, shifts = 0;
        int64_t previous = plan->cut - 1, offset = 0;
        if (oracle->forward) {
            for (int64_t at = plan->cut; at < plan->end; ++at) {
                int64_t id = oracle->forward[at - oracle->cut];
                if (id < 0) continue;
                int64_t predicted = plan->forward[at - plan->cut];
                if (id == predicted) equal++;
                else wrong++;
                if (predicted - id != offset) {
                    if (shifts < 16) report_allocation_offset(d, previous, at, predicted, id);
                    shifts++;
                    offset = predicted - id;
                }
                previous = at;
            }
        }
        fprintf(stderr, "LIVE_BUILD_ALLOC_SHIFTS %d %zu\\n", d, shifts);""",
)
args.output.write_text(source)
