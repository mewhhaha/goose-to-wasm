#!/usr/bin/env python3
"""Project codec scratch rows and checker events into the receiver's order."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('plans', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f'expected one occurrence of {old!r}, found {source.count(old)}')
        source = source.replace(old, new, 1)

    definitions, initializers = args.plans.read_text().split('/* NEW PLANS */\n')
    update('static const BatchBodyPlan batch_plans[] = {', r'''
typedef struct {
    int32_t row;
    int64_t before, after;
} SeenDelta;

typedef struct {
    int64_t receiver;
    const uint16_t *kept;
    size_t count;
    const SeenDelta *seen;
    size_t seen_count;
} ScratchShape;

''' + definitions + 'static const BatchBodyPlan batch_plans[] = {\n' + initializers.rstrip())
    update('''        const bool keep_namespace = result.kind == patch->before.kind &&
                                    result.scope == patch->before.scope;''',
           '''        const bool shared_namespace = (patch->before.kind == NK_NAME ||
                                       patch->before.kind == NK_TYPE_NAME) &&
                                      patch->before.aux >= 0 && result.scope >= 0 &&
                                      result.scope < common[O_TOKENS];
        const bool keep_namespace = result.scope == patch->before.scope &&
                                    (result.kind == patch->before.kind || shared_namespace);''')
    update('static size_t batch_scratch_slot;',
           'static size_t batch_scratch_slot;\nstatic const ScratchShape *batch_scratch_shape;')
    update('''        batch_active = plan;
        batch_local_fn = fn;''', '''        batch_active = plan;
        batch_scratch_shape = NULL;
        for (size_t shape = 0; shape < sizeof scratch_shapes / sizeof *scratch_shapes; ++shape)
            if (plan->receiver == scratch_shapes[shape].receiver)
                batch_scratch_shape = &scratch_shapes[shape];
        batch_local_fn = fn;''')
    update('''    } else if (table == T_C_integer_work) {
        // Scratch cells share a layout across several kinds of IDs.''',
           '''    } else if (table == T_C_interval_work) {
        row_i64(row, 16, O_INTERVAL);
        row_i64(row, 24, O_TOKENS);
        row_i64(row, 32, O_TOKENS);
    } else if (table == T_C_integer_work) {
        // Scratch cells share a layout across several kinds of IDs.''')
    update('''        row_i64(row, 8, O_INTEGER);
    } else {
        state_relocate(table, row);''', '''        if (!batch_scratch_shape) row_i64(row, 8, O_INTEGER);
    } else {
        state_relocate(table, row);''')

    anchor = 'static bool replay_stage_tables(GRef p, GRef c, int64_t need_path, unsigned *external) {'
    update(anchor, r'''/* Number of retained rows with an original index below a cursor. */
static size_t scratch_rank(const ScratchShape *shape, size_t index) {
    size_t first = 0, end = shape->count;
    while (first < end) {
        size_t mid = first + (end - first) / 2;
        if (shape->kept[mid] < index) first = mid + 1;
        else end = mid;
    }
    return first;
}

static bool replay_project_scratch(const ReplayTablePlan *t, const uint8_t *src, uint8_t *dst,
                                   int64_t from_path, int64_t to_path) {
    const ScratchShape *shape = batch_scratch_shape;
    const size_t count = (size_t)(t->sender_end - t->sender_begin);
    if (t->mutation_count || t->width != 16 || count >= 1024 ||
        (size_t)(t->receiver_end - t->receiver_begin) != shape->count)
        return false;
    for (size_t i = 0; i < shape->count; ++i) {
        size_t source = shape->kept[i];
        if (source >= count || (i && source <= shape->kept[i - 1])) return false;
        uint8_t *row = dst + i * 16;
        memcpy(row, src + source * 16, 16);
        int64_t link = cell64(row, 8);
        size_t previous = source;
        while (link >= 0) {
            if (link < t->sender_begin || link >= t->sender_end) return false;
            size_t index = link - t->sender_begin;
            if (index <= previous) return false;
            size_t slot = scratch_rank(shape, index);
            if (slot < shape->count && shape->kept[slot] == index) {
                link = t->receiver_begin + slot;
                break;
            }
            previous = index;
            link = cell64(src + index * 16, 8);
        }
        live_set_word(row, 8, link);
        batch_scratch_slot = i;
        replay_fields(t->table, row, from_path, to_path);
    }
    return true;
}

static bool replay_seen_rows(GRef p, GRef c, int64_t start, bool after, bool apply) {
    if (!batch_scratch_shape) return true;
    const ScratchShape *shape = batch_scratch_shape;
    OwnerRows vars = owner_table(p, c, T_C_variables);
    for (size_t i = 0; i < shape->seen_count; ++i) {
        const SeenDelta *delta = &shape->seen[i];
        if (delta->row < 0 || delta->row >= vars.len || vars.width != 84) return false;
        const uint8_t *row = owner_row(vars, delta->row, 84);
        int64_t expected = start + (after ? delta->after : delta->before);
        if (cell64(row, 68) != expected) return false;
        if (apply) live_set_word((uint8_t *)row, 68, start + delta->after);
    }
    return true;
}

''' + anchor)
    update('''        uint8_t default_row[SPARSE_WIDTH];
        if (t->dense) {
            state_default(t->table, default_row, t->width);
            for (int64_t j = t->receiver_begin; j < t->receiver_end; j++)''',
           '''        if (t->table == T_C_integer_work && batch_scratch_shape) {
            if (!replay_project_scratch(t, pack->bytes + in, replay_staged->bytes + out,
                                        pack->need_path, need_path)) return false;
            in += replay_append_bytes(t, true);
            out += target_bytes;
            continue;
        }
        uint8_t default_row[SPARSE_WIDTH];
        if (t->dense) {
            state_default(t->table, default_row, t->width);
            for (int64_t j = t->receiver_begin; j < t->receiver_end; j++)''')
    update('''        for (size_t d = 0; d < O_COUNT; d++) {
            event.begin[d] += at[d] - sender->begin[d];
            event.end[d] += at[d] - sender->begin[d];
        }
        replay_staged->events[i] = event;''', '''        for (size_t d = 0; d < O_COUNT; d++) {
            if (d == O_INTEGER && batch_scratch_shape) {
                int64_t lo = event.begin[d] - sender->begin[d];
                int64_t hi = event.end[d] - sender->begin[d];
                if (lo < 0 || hi < lo || event.end[d] > sender->end[d]) return false;
                event.begin[d] = at[d] + scratch_rank(batch_scratch_shape, (size_t)lo);
                event.end[d] = at[d] + scratch_rank(batch_scratch_shape, (size_t)hi);
            } else {
                event.begin[d] += at[d] - sender->begin[d];
                event.end[d] += at[d] - sender->begin[d];
            }
        }
        replay_staged->events[i] = event;''')
    update('''        memcmp(at, replay_receiver_length, sizeof replay_receiver_length)) return false;''',
           '''        memcmp(at, replay_receiver_length, sizeof replay_receiver_length) ||
        !replay_seen_rows(p, c, at[O_FLOW], false, false)) return false;''')
    update('''    size_t cursor = 0, differences = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++)''', '''    size_t cursor = 0;
    size_t differences = !replay_seen_rows(p, c, event->begin[O_FLOW], true, false);
    for (size_t i = 0; i < REPLAY_TABLES; i++)''')
    update('''    replay_commit_tables(p, c);
    uint64_t rows = delta_ns();''', '''    replay_commit_tables(p, c);
    SPARSE_REQUIRE(replay_seen_rows(p, c, at[O_FLOW], false, true));
    uint64_t rows = delta_ns();''')

    args.output.write_text(source)


if __name__ == '__main__':
    main()
