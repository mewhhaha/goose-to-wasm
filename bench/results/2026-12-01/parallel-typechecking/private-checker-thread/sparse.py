#!/usr/bin/env python3
"""Guard the omitted pages of a sparse private checker checkout."""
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


replace('''static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {
    (void)ctx;
    uint8_t *hit = (uint8_t *)info->si_addr;''',
        '''static void checkout_guard_fault(uintptr_t address);
static void gs_fault_handler(int sig, siginfo_t *info, void *ctx) {
    (void)ctx;
    uint8_t *hit = (uint8_t *)info->si_addr;
    checkout_guard_fault((uintptr_t)hit);''')
replace('''    const uint8_t *source;
} CheckoutExtent;''', '''    const uint8_t *source;
    uint8_t *keep;
    size_t guarded_pages;
    int table;
} CheckoutExtent;''')
replace('''    size_t extent_count, bytes;
    const uint8_t *launch_bytes;''', '''    size_t extent_count, bytes, copied;
    const uint8_t *launch_bytes;''')
replace('''static GS_TLS jmp_buf *checkout_failure;

static void checkout_reject(int code) {
    if (checkout_failure) longjmp(*checkout_failure, code);''', '''static GS_TLS sigjmp_buf *checkout_failure;
static GS_TLS Checkout *running_checkout;

static void checkout_guard_fault(uintptr_t address) {
    const Checkout *task = running_checkout;
    if (!task || !checkout_failure) return;
    for (size_t i = 0; i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        if (!extent->keep) continue;
        uintptr_t base = (uintptr_t)task->regions[extent->slot].base;
        size_t page = (address - base) / native_page;
        if (address < base || page >= extent->guarded_pages || extent->keep[page]) continue;
        report_sparse_hole((size_t)extent->table, page);
        siglongjmp(*checkout_failure, 96);
    }
}

static void checkout_reject(int code) {
    if (checkout_failure) siglongjmp(*checkout_failure, code);''')
replace('''        (CheckoutExtent){slot, bytes, *file_at, old->base};''',
        '''        (CheckoutExtent){.slot = slot, .bytes = bytes, .offset = *file_at, .source = old->base};''')
replace('''    copy.blocks = calloc(task->extent_count + task->bytes / block_bytes, sizeof *copy.blocks);''',
        '''    copy.blocks = calloc(task->extent_count + task->bytes / native_page, sizeof *copy.blocks);''')
replace('''        for (size_t offset = 0; offset < extent->bytes;) {
            size_t remaining = extent->bytes - offset;
            size_t bytes = remaining < block_bytes ? remaining : block_bytes;
            copy.blocks[copy.count++] = (struct CheckoutBlock){
                extent->source + offset, extent->offset + offset, bytes,
            };
            offset += bytes;
        }''', '''        for (size_t offset = 0; offset < extent->bytes;) {
            size_t page = offset / native_page;
            if (page < extent->guarded_pages && !extent->keep[page]) {
                offset += native_page;
                continue;
            }
            size_t limit = extent->bytes - offset;
            if (limit > block_bytes) limit = block_bytes;
            size_t bytes = native_page;
            while (bytes < limit) {
                size_t next = (offset + bytes) / native_page;
                if (next < extent->guarded_pages && !extent->keep[next]) break;
                bytes += native_page;
            }
            copy.blocks[copy.count++] = (struct CheckoutBlock){
                extent->source + offset, extent->offset + offset, bytes,
            };
            task->copied += bytes;
            offset += bytes;
        }''')
replace('''        ok = mmap(base, extent->bytes, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_FIXED, fd, (off_t)extent->offset) == base;''',
        '''        ok = mmap(base, extent->bytes, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_FIXED, fd, (off_t)extent->offset) == base;
        for (size_t page = 0; ok && page < extent->guarded_pages;) {
            if (extent->keep[page]) { page++; continue; }
            size_t first = page++;
            while (page < extent->guarded_pages && !extent->keep[page]) page++;
            ok = mprotect((uint8_t *)base + first * native_page, (page - first) * native_page,
                          PROT_NONE) == 0;
        }''')
replace('''    free(task->extents);
    memset(task, 0, sizeof *task);''', '''    for (size_t i = 0; i < task->extent_count; i++) free(task->extents[i].keep);
    free(task->extents);
    memset(task, 0, sizeof *task);''')
replace('static bool checkout_snapshot(Checkout *task, GRef p, GRef c) {', r'''
static CheckoutExtent *checkout_extent(Checkout *task, const GRegion *region) {
    size_t slot = (size_t)(region - task->regions);
    for (size_t i = 0; i < task->extent_count; i++)
        if (task->extents[i].slot == slot) return &task->extents[i];
    return NULL;
}

static bool checkout_apply_plan(Checkout *task) {
    const char *path = getenv("GOOSE_COMPILE_PRIVATE_PLAN");
    if (!path) return true;
    FILE *f = fopen(path, "r");
    if (!f) return false;
    size_t first, end;
    char tag;
    int fields;
    bool valid = true, seen[DELTA_TABLES] = {0};
    CheckoutExtent *selected = NULL;
    while ((fields = fscanf(f, " %c %zu %zu", &tag, &first, &end)) == 3) {
        if (tag == 'T') {
            if (first >= DELTA_TABLES || seen[first] || !end) { valid = false; break; }
            seen[first] = true;
            const SparseBefore *prior = &sparse_before[first];
            GArray local = sparse_array(&task->program, &task->checker, first);
            selected = NULL;
            if (!prior->watch || prior->watch != prior->array.len || local.data != local.region->base)
                continue;
            size_t bytes = (size_t)prior->watch * (size_t)prior->width;
            size_t pages = (bytes + native_page - 1) / native_page;
            if (pages != end) { valid = false; break; }

            size_t occupants = 0;
            for (size_t i = 0; i < task->field_count; i++)
                occupants += task->headers[i].region == local.region && task->headers[i].len != 0;
            if (occupants != 1) continue;

            selected = checkout_extent(task, local.region);
            if (!selected || selected->keep || selected->bytes / native_page < pages) {
                valid = false;
                break;
            }
            selected->keep = calloc(pages, 1);
            SPARSE_REQUIRE(selected->keep);
            selected->guarded_pages = pages;
            selected->table = (int)first;
        } else if (tag == 'R' && first < end) {
            if (!selected) continue;
            if (end > selected->guarded_pages) { valid = false; break; }
            memset(selected->keep + first, 1, end - first);
        } else {
            valid = false;
            break;
        }
    }
    valid &= fields == EOF && !ferror(f);
    fclose(f);
    return valid;
}

static bool checkout_snapshot(Checkout *task, GRef p, GRef c) {''')
replace('''    if (!checkout_headers(task, fields, sizeof fields / sizeof *fields) ||
        !checkout_file''', '''    if (!checkout_headers(task, fields, sizeof fields / sizeof *fields) ||
        !checkout_apply_plan(task) || !checkout_file''')
replace('''            size_t extent = 0;
            const size_t slot = (size_t)(table.array.region - task->regions);
            while (extent < task->extent_count && task->extents[extent].slot != slot) extent++;
            if (extent == task->extent_count) return false;
            const CheckoutExtent *image = &task->extents[extent];''',
        '''            const CheckoutExtent *image = checkout_extent(task, table.array.region);
            if (!image) return false;''')
replace('''            table.mirror = calloc(pages, sizeof *table.mirror);
            SPARSE_REQUIRE(table.mirror);''', '''            table.mirror = calloc(pages, sizeof *table.mirror);
            if (image->keep) table.pages = calloc(pages, sizeof *table.pages);
            SPARSE_REQUIRE(table.mirror && (!image->keep || table.pages));''')
replace('''            for (size_t page = 0; page < pages; page++)
                table.mirror[page] = start + page * native_page;''', '''            size_t first_page = (table.first - allocation) / native_page;
            for (size_t page = 0; page < pages; page++) {
                size_t absolute = first_page + page;
                if (absolute >= image->guarded_pages || image->keep[absolute])
                    table.mirror[page] = start + page * native_page;
            }''')
replace('''    for (size_t i = 0; i < DELTA_TABLES; i++) free((void *)task->tables[i].mirror);''',
        '''    for (size_t i = 0; i < DELTA_TABLES; i++) {
        free((void *)task->tables[i].mirror);
        free(task->tables[i].pages);
    }''')
replace('''    jmp_buf failed;
    checkout_failure = &failed;
    const int code = setjmp(failed);
    if (!code) {''', '''    sigjmp_buf failed;
    const int code = sigsetjmp(failed, 1);
    if (!code) {
        checkout_failure = &failed;
        running_checkout = task;''')
replace('''    checkout_failure = NULL;
    task->result = code;''', '''    checkout_failure = NULL;
    running_checkout = NULL;
    task->result = code;''')
replace('''    fprintf(stderr, "LIVE_CHECKOUT_START %zu %zu %" PRIu64 "\\n",
            checkout.extent_count, checkout.bytes, delta_ns() - before);''',
        '''    fprintf(stderr, "LIVE_CHECKOUT_START %zu %zu %" PRIu64 "\\n",
            checkout.extent_count, checkout.bytes, delta_ns() - before);
    fprintf(stderr, "LIVE_CHECKOUT_COPIED %zu\\n", checkout.copied);''')
args.output.write_text(source)
