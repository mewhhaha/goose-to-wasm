#!/usr/bin/env python3
"""Trace the serial function body order outside the current Blot2 checkpoints."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('''static GS_NORETURN void gs_end(int code) {
    if (!gs_end_first()) gs_park();''', '''static void write_body_timeline(void);
static GS_NORETURN void gs_end(int code) {
    if (!gs_end_first()) gs_park();
    write_body_timeline();''')
replace('uint8_t gt_owner_active(void) { return owned_side >= 0 || owner_tracking != 0 || prepare_ordered_tape != NULL; }',
        r'''typedef struct {
    uint64_t time;
    int64_t tag, node, token, node_count, specialization_count;
} BodyTimeline;

static BodyTimeline *body_timeline;
static size_t body_timeline_count, body_timeline_capacity;
static const char *body_timeline_path;
static bool body_timeline_initialized;

static void write_body_timeline(void) {
    if (!body_timeline_path) return;
    FILE *f = fopen(body_timeline_path, "w");
    assert(f);
    for (size_t i = 0; i < body_timeline_count; ++i) {
        const BodyTimeline *entry = &body_timeline[i];
        assert(fprintf(f, "%" PRIu64 "\t%" PRId64 "\t%" PRId64 "\t%" PRId64
                          "\t%" PRId64 "\t%" PRId64 "\n",
                       entry->time, entry->tag, entry->node, entry->token,
                       entry->node_count, entry->specialization_count) >= 0);
    }
    assert(fclose(f) == 0);
    free(body_timeline);
    body_timeline_path = NULL;
}

static void record_body_timeline(int64_t tag, int64_t node, int64_t token,
                                 int64_t nodes, int64_t specs) {
    if (body_timeline_count == body_timeline_capacity) {
        body_timeline_capacity = body_timeline_capacity ? body_timeline_capacity * 2 : 4096;
        body_timeline = realloc(body_timeline, body_timeline_capacity * sizeof *body_timeline);
        assert(body_timeline);
    }
    body_timeline[body_timeline_count++] = (BodyTimeline){delta_ns(), tag, node, token, nodes, specs};
}

uint8_t gt_owner_active(void) {
    if (!body_timeline_initialized) {
        body_timeline_initialized = true;
        body_timeline_path = getenv("GOOSE_BODY_TIMELINE");
        if (body_timeline_path) assert(atexit(write_body_timeline) == 0);
    }
    return body_timeline_path || owned_side >= 0 || owner_tracking != 0 || prepare_ordered_tape != NULL;
}''')
replace('''    if (retire_owner_event(event, function)) return;
    if (!owner_tracking) abort();''', '''    if (body_timeline_path) {
        record_body_timeline(event, function, token, nodes, specs);
        return;
    }
    if (retire_owner_event(event, function)) return;
    if (!owner_tracking) abort();''')
replace('''    char row[240];
    int n = snprintf(row, sizeof row, "SITE''', '''    if (body_timeline_path) {
        record_body_timeline(checked ? 102 : 101, target, token, node, original);
        return;
    }
    char row[240];
    int n = snprintf(row, sizeof row, "SITE''')
args.output.write_text(source)
