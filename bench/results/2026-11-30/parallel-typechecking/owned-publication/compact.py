"""Encode changed Node fields with a bitmask and preserve the merge checks."""
from pathlib import Path

sparse = Path("sparse.c")
source = sparse.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("static int native_signals[2];", "static int native_signals[2], compact_nodes;")
replace("    native_shared->launch = delta_ns();", """    native_shared->launch = delta_ns();
    compact_nodes = getenv("GOOSE_NATIVE_WHOLE_NODES") == NULL;""")
replace("static void sparse_row(const SparseBefore", """enum { NODE_FIELDS = 14, NODE_KIND = 2, NODE_AUX = 13 };
static size_t sparse_node_width(size_t field) { return field < 2 ? 8 : 4; }

static int sparse_compact_node(size_t table) {
    return compact_nodes && (table == T_P_nodes || table == T_C_syntax_nodes);
}

static void sparse_node_record(const uint8_t *old, const uint8_t *worker) {
    uint8_t record[2 + 2 * 64 + 4];
    uint16_t mask = 0;
    size_t pos = 0, next = sizeof mask;
    for (size_t field = 0; field < NODE_FIELDS; ++field) {
        size_t width = sparse_node_width(field);
        if (memcmp(old + pos, worker + pos, width) != 0) {
            mask |= (uint16_t)(1U << field);
            memcpy(record + next, old + pos, width);
            memcpy(record + next + width, worker + pos, width);
            next += 2 * width;
        }
        pos += width;
    }
    SPARSE_REQUIRE(mask != 0 && pos == 64);
    // The relocator uses the worker's kind to interpret a changed aux value.
    if ((mask & (1U << NODE_AUX)) && !(mask & (1U << NODE_KIND))) {
        memcpy(record + next, worker + 16, 4);
        next += 4;
    }
    memcpy(record, &mask, sizeof mask);
    sparse_copy(record, next);
}

static void sparse_row(const SparseBefore""")
replace("""                sparse_copy(original, width);
                sparse_copy(current, width);""", """                if (sparse_compact_node(i)) {
                    SPARSE_REQUIRE(width == 64);
                    sparse_node_record(original, current);
                } else {
                    sparse_copy(original, width);
                    sparse_copy(current, width);
                }""")
sparse.write_text(source)

merge = Path("merge.c")
source = merge.read_text()
replace("static void merge_row_table(NativeMerge *m,size_t table) {", """static void merge_field(uint8_t *out, const uint8_t *old, const uint8_t *change,
                        size_t width, size_t table, uint32_t row, size_t offset) {
    if (memcmp(out, old, width) && memcmp(out, change, width)) {
        fprintf(stderr, "NATIVE_CONFLICT %zu %" PRIu32 " %zu\\n", table, row, offset);
        abort();
    }
    memcpy(out, change, width);
}

static const uint8_t *merge_node_mutation(NativeMerge *m, size_t table, uint32_t row,
                                          uint8_t *out, const uint8_t *log, const uint8_t *end) {
    uint16_t mask;
    SPARSE_REQUIRE(end-log >= (ptrdiff_t)sizeof mask);
    memcpy(&mask, log, sizeof mask);
    log += sizeof mask;
    SPARSE_REQUIRE(mask && (mask >> NODE_FIELDS) == 0);
    uint8_t changed[64] = {0};
    const uint8_t *original[NODE_FIELDS];
    size_t pos = 0;
    for (size_t field = 0; field < NODE_FIELDS; ++field) {
        size_t width = sparse_node_width(field);
        if (mask & (1U << field)) {
            SPARSE_REQUIRE(end-log >= (ptrdiff_t)(2*width));
            original[field] = log;
            memcpy(changed + pos, log + width, width);
            log += 2*width;
        }
        pos += width;
    }
    if ((mask & (1U << NODE_AUX)) && !(mask & (1U << NODE_KIND))) {
        SPARSE_REQUIRE(end-log >= 4);
        memcpy(changed + 16, log, 4);
        log += 4;
    }
    relocate_row(m, table, changed);
    pos = 0;
    for (size_t field = 0; field < NODE_FIELDS; ++field) {
        size_t width = sparse_node_width(field);
        if (mask & (1U << field))
            merge_field(out + pos, original[field], changed + pos, width, table, row, pos);
        pos += width;
    }
    return log;
}

static void merge_row_table(NativeMerge *m,size_t table) {""")
replace("""    const uint8_t *log=native_shared->data+d->mutations;
    for(int64_t i=0;i<d->count;i++,log+=4+2*width) {
        uint32_t index;memcpy(&index,log,4);
        int64_t slot=row_slot(m,table,index);
        SPARSE_REQUIRE(index<(uint64_t)first && slot>=0 && slot<final);
        const uint8_t *old=log+4,*worker=old+width;
        uint8_t *out=data+(size_t)slot*width;""", """    const uint8_t *log=native_shared->data+d->mutations;
    const uint8_t *end=native_shared->data+d->appended;
    for(int64_t i=0;i<d->count;i++) {
        SPARSE_REQUIRE(end-log >= 4);
        uint32_t index;memcpy(&index,log,4);
        log += 4;
        int64_t slot=row_slot(m,table,index);
        SPARSE_REQUIRE(index<(uint64_t)first && slot>=0 && slot<final);
        uint8_t *out=data+(size_t)slot*width;
        if (sparse_compact_node(table)) {
            SPARSE_REQUIRE(width==64);
            log=merge_node_mutation(m,table,index,out,log,end);
            continue;
        }
        SPARSE_REQUIRE(end-log >= (ptrdiff_t)(2*width));
        const uint8_t *old=log,*worker=old+width;
        log+=2*width;""")
replace("""            if(memcmp(old+at,worker+at,field)) {
                if(memcmp(out+at,old+at,field) && memcmp(out+at,changed+at,field)) {
                    fprintf(stderr,"NATIVE_CONFLICT %zu %" PRIu32 " %zu\\n",table,index,at);
                    abort();
                }
                memcpy(out+at,changed+at,field);
            }""", """            if(memcmp(old+at,worker+at,field))
                merge_field(out+at,old+at,changed+at,field,table,index,at);""")
replace("    const uint8_t *append=work_appends(table);", """    SPARSE_REQUIRE(log==end);
    const uint8_t *append=work_appends(table);""")
merge.write_text(source)
