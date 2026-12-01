#!/usr/bin/env python3
"""Record the live changes made by one checker body in each worker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void sparse_fault(int signal_number, siginfo_t *info, void *context) {',
        r'''/* Record the value seen at this body's entry even on pages that
   the launch-level tracker has already made writable. */
typedef struct {
    uintptr_t first, end;
} ReverseWriteRange;
enum { REVERSE_WRITE_PAGE_LIMIT = 8192, REVERSE_WRITE_RANGE_LIMIT = 4096 };
typedef struct {
    GArray now;
    uintptr_t first, end;
    size_t width;
    uint32_t *saved;
} ReverseWriteTable;

static const char *reverse_write_path;
static bool reverse_watching;
static size_t reverse_write_range_count;
static volatile sig_atomic_t reverse_write_page_count;
static ReverseWriteRange reverse_write_ranges[REVERSE_WRITE_RANGE_LIMIT];
static ReverseWriteTable reverse_write_tables[DELTA_TABLES];
static uint8_t *reverse_write_pages;
static uint8_t reverse_write_program[sizeof(DeltaProgram)], reverse_write_checker[sizeof(DeltaChecker)];
static int64_t reverse_write_begin[O_COUNT];
static uint64_t reverse_write_start;

static bool reverse_write_fault(uintptr_t page, void *context) {
    const ucontext_t *machine = context;
    if (!(machine->uc_mcontext.gregs[REG_ERR] & 2)) return false;
    for (size_t t = 0; t < DELTA_TABLES; t++) {
        const ReverseWriteTable *table = &reverse_write_tables[t];
        if (page < table->first || page >= table->end) continue;
        size_t pos = (page - table->first) / native_page;
        if (!table->saved[pos]) {
            if (reverse_write_page_count == REVERSE_WRITE_PAGE_LIMIT) _exit(97);
            memcpy(reverse_write_pages + (size_t)reverse_write_page_count * native_page,
                   (const void *)page, native_page);
            table->saved[pos] = ++reverse_write_page_count;
        }
    }
    for (size_t r = 0; r < reverse_write_range_count; r++) {
        const ReverseWriteRange *range = &reverse_write_ranges[r];
        if (page < range->first || page >= range->end) continue;
        if (mprotect((void *)page, native_page, PROT_READ | PROT_WRITE) != 0) _exit(98);
        return true;
    }
    return false;
}

static void sparse_fault(int signal_number, siginfo_t *info, void *context) {''')
replace('''    if (freeze_appends && frozen_append_fault(page)) return;''',
        '''    if (reverse_watching && reverse_write_fault(page, context)) return;
    if (freeze_appends && frozen_append_fault(page)) return;''')

replace('static int reverse_role(void) {',
        r'''static int compare_reverse_ranges(const void *av, const void *bv) {
    const ReverseWriteRange *a = av, *b = bv;
    return (a->first > b->first) - (a->first < b->first);
}

static void reverse_write_track(GRef p, GRef c, const int64_t *at) {
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    SPARSE_REQUIRE(!reverse_watching);
    reverse_write_start = delta_ns();
    memcpy(reverse_write_begin, at, sizeof reverse_write_begin);
    memcpy(reverse_write_program, program, sizeof reverse_write_program);
    memcpy(reverse_write_checker, checker, sizeof reverse_write_checker);

    for (size_t i = 0; i < DELTA_TABLES; i++) {
        ReverseWriteTable *t = &reverse_write_tables[i];
        t->now = sparse_array(program, checker, i);
        const GArray *a = &t->now;
        if (!a->region || !a->len) continue;
        t->width = (size_t)a->region->width;
        uintptr_t first = (uintptr_t)a->data;
        uintptr_t end = first + (size_t)a->len * t->width;
        t->first = first & ~(native_page - 1);
        t->end = (end + native_page - 1) & ~(native_page - 1);
        /* Goose arrays use dedicated virtual regions. Snapshots must not
           protect the ordinary stack or unrelated heap allocations. */
        SPARSE_REQUIRE(t->width && t->width <= SPARSE_WIDTH &&
                       t->first >= (uintptr_t)a->region->base &&
                       t->end <= (uintptr_t)a->region->base + a->region->usable);
        t->saved = calloc((t->end - t->first) / native_page, sizeof *t->saved);
        SPARSE_REQUIRE(t->saved);
    }

    FILE *maps = fopen("/proc/self/maps", "re");
    SPARSE_REQUIRE(maps);
    char line[512];
    while (fgets(line, sizeof line, maps)) {
        uintptr_t first, end;
        char flags[5];
        if (sscanf(line, "%" SCNxPTR "-%" SCNxPTR " %4s", &first, &end, flags) != 3 ||
            flags[0] != 'r' || flags[1] != 'w') continue;
        for (size_t i = 0; i < DELTA_TABLES; i++) {
            const ReverseWriteTable *t = &reverse_write_tables[i];
            uintptr_t lo = first > t->first ? first : t->first;
            uintptr_t hi = end < t->end ? end : t->end;
            if (lo >= hi) continue;
            SPARSE_REQUIRE(reverse_write_range_count < REVERSE_WRITE_RANGE_LIMIT);
            reverse_write_ranges[reverse_write_range_count++] = (ReverseWriteRange){lo, hi};
        }
    }
    SPARSE_REQUIRE(fclose(maps) == 0);
    qsort(reverse_write_ranges, reverse_write_range_count, sizeof *reverse_write_ranges,
          compare_reverse_ranges);
    size_t ranges = 0;
    for (size_t r = 0; r < reverse_write_range_count; r++) {
        ReverseWriteRange current = reverse_write_ranges[r];
        if (ranges && current.first <= reverse_write_ranges[ranges-1].end) {
            if (current.end > reverse_write_ranges[ranges-1].end)
                reverse_write_ranges[ranges-1].end = current.end;
        } else reverse_write_ranges[ranges++] = current;
    }
    reverse_write_range_count = ranges;
    reverse_write_pages = mmap(NULL, REVERSE_WRITE_PAGE_LIMIT * native_page, PROT_READ | PROT_WRITE,
                              MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(reverse_write_pages != MAP_FAILED);
    reverse_write_page_count = 0;
    for (size_t r = 0; r < ranges; r++) {
        const ReverseWriteRange *range = &reverse_write_ranges[r];
        SPARSE_REQUIRE(mprotect((void *)range->first, range->end - range->first, PROT_READ) == 0);
    }
    reverse_watching = true;
}

static void reverse_write_bytes(FILE *out, const void *bytes, size_t count) {
    if (count) SPARSE_REQUIRE(fwrite(bytes, 1, count, out) == count);
}

static void reverse_write_old_row(uint8_t *out, const ReverseWriteTable *t, uintptr_t address) {
    size_t left = t->width;
    while (left) {
        size_t byte = address & (native_page - 1);
        size_t page = (address - t->first) / native_page;
        size_t count = native_page - byte;
        if (count > left) count = left;
        uint32_t saved = t->saved[page];
        memcpy(out, saved ? reverse_write_pages + (size_t)(saved - 1) * native_page + byte :
                     (const void *)address, count);
        out += count;
        address += count;
        left -= count;
    }
}

static size_t reverse_write_table(FILE *out, size_t i, const GArray *after) {
    ReverseWriteTable *t = &reverse_write_tables[i];
    int64_t before = t->now.len;
    if (!before && !after->len) return 0;
    size_t width = t->width ? t->width : (size_t)after->region->width;
    if (before && after->len)
        SPARSE_REQUIRE(width == (size_t)after->region->width && after->data == t->now.data);

    size_t rows = 0;
    uintptr_t data = (uintptr_t)t->now.data;
    int64_t common = before < after->len ? before : after->len;
    int64_t next = 0;
    for (size_t page = 0; page < (t->end - t->first) / native_page; page++) {
        if (!t->saved[page]) continue;
        uintptr_t address = t->first + page * native_page;
        int64_t first = address <= data ? 0 : (int64_t)((address - data) / width);
        int64_t end = (int64_t)((address + native_page - data + width - 1) / width);
        if (first < next) first = next;
        if (end > common) end = common;
        for (int64_t row = first; row < end; row++) {
            uint8_t old[SPARSE_WIDTH];
            uintptr_t at = data + (size_t)row * width;
            reverse_write_old_row(old, t, at);
            if (!memcmp(old, (const void *)at, width)) continue;
            int64_t header[] = {(int64_t)i, row, (int64_t)width};
            reverse_write_bytes(out, header, sizeof header);
            reverse_write_bytes(out, old, width);
            reverse_write_bytes(out, (const void *)at, width);
            rows++;
        }
        next = end;
    }
    if (before != after->len) {
        int64_t header[] = {(int64_t)i, -1, (int64_t)width, before, after->len};
        reverse_write_bytes(out, header, sizeof header);
        if (after->len > before)
            reverse_write_bytes(out, after->data + (size_t)before * width,
                                (size_t)(after->len - before) * width);
    }
    if (rows || before != after->len) {
        fprintf(stderr, "LIVE_REVERSE_WRITE_TABLE %" PRId64 " %zu %zu %" PRId64 " %" PRId64 " %zu\n",
                stream_target, i, width, before, after->len, rows);
    }
    return rows;
}

static void reverse_write_state(GRef p, GRef c, int role, const OwnedEvent *event) {
    SPARSE_REQUIRE(reverse_watching);
    reverse_watching = false;
    uint64_t left = delta_ns();
    for (size_t r = 0; r < reverse_write_range_count; r++) {
        const ReverseWriteRange *range = &reverse_write_ranges[r];
        SPARSE_REQUIRE(mprotect((void *)range->first, range->end - range->first,
                               PROT_READ | PROT_WRITE) == 0);
    }
    char *path = NULL;
    SPARSE_REQUIRE(asprintf(&path, "%s.%s", reverse_write_path, role == 0 ? "prepare" : "complete") > 0);
    FILE *out = fopen(path, "wbe");
    SPARSE_REQUIRE(out);
    free(path);
    int64_t header[] = {INT64_C(0x474f4f5345424f44), DELTA_TABLES, O_COUNT,
                        sizeof(DeltaProgram), sizeof(DeltaChecker)};
    reverse_write_bytes(out, header, sizeof header);
    reverse_write_bytes(out, owned->base, sizeof owned->base);
    reverse_write_bytes(out, reverse_write_begin, sizeof reverse_write_begin);
    reverse_write_bytes(out, event->end, sizeof event->end);
    uint8_t program[sizeof(DeltaProgram)], checker[sizeof(DeltaChecker)];
    memcpy(program, g_address(p), sizeof program);
    memcpy(checker, g_address(c), sizeof checker);
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        bool in_program = i < DELTA_COUNT(delta_model);
        size_t offset = in_program ? delta_model[i] : delta_checker[i - DELTA_COUNT(delta_model)];
        memset((in_program ? program : checker) + offset, 0, sizeof(GRef));
        memset((in_program ? reverse_write_program : reverse_write_checker) + offset, 0, sizeof(GRef));
    }
    reverse_write_bytes(out, reverse_write_program, sizeof reverse_write_program);
    reverse_write_bytes(out, program, sizeof program);
    reverse_write_bytes(out, reverse_write_checker, sizeof reverse_write_checker);
    reverse_write_bytes(out, checker, sizeof checker);

    const DeltaProgram *live_p = (const DeltaProgram *)g_address(p);
    const DeltaChecker *live_c = (const DeltaChecker *)g_address(c);
    size_t rows = 0;
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        GArray after = sparse_array(live_p, live_c, i);
        rows += reverse_write_table(out, i, &after);
        free(reverse_write_tables[i].saved);
    }
    SPARSE_REQUIRE(fclose(out) == 0);
    fprintf(stderr, "LIVE_REVERSE_WRITES %d %d %zu %zu %" PRIu64 " %" PRIu64 "\n",
            role, (int)reverse_write_page_count, reverse_write_range_count, rows,
            left - reverse_write_start, delta_ns() - left);
    SPARSE_REQUIRE(munmap(reverse_write_pages, REVERSE_WRITE_PAGE_LIMIT * native_page) == 0);
    reverse_write_range_count = 0;
    memset(reverse_write_tables, 0, sizeof reverse_write_tables);
}

static int reverse_role(void) {''')

replace('''    if (reverse_role() != 1) return;
    const ReverseSlice''',
        '''    int role = reverse_role();
    if (role < 0) return;
    if (reverse_write_path) reverse_write_track(p, c, lengths);
    if (role != 1) return;
    const ReverseSlice''')
replace('''    if (role < 0) return;
    if (role == 1)
        reverse_verify_specs''',
        '''    if (role < 0) return;
    if (reverse_write_path) reverse_write_state(checkpoint_program, checkpoint_checker, role, event);
    if (role == 1)
        reverse_verify_specs''')
replace('''    reverse_slice_enabled = getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''',
        '''    reverse_write_path = getenv("GOOSE_NATIVE_REVERSE_WRITE_TRACE");
    reverse_slice_enabled = reverse_write_path || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''')
args.output.write_text(source)
