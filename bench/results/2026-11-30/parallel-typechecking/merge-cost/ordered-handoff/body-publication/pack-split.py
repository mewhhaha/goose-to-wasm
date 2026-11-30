#!/usr/bin/env python3
"""Encode the node table in a different worker thread from the other packet tables."""
import argparse
from pathlib import Path
from textwrap import dedent, indent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "    size_t bytes, dirty_pages, changed_rows, faults, shared_append_bytes, append_tail_bytes;",
    """    size_t bytes, pack_gap, dirty_pages, changed_rows, faults;
    size_t shared_append_bytes, append_tail_bytes;""",
)
replace(
    "static size_t sparse_copy(const void *data, size_t size);",
    """typedef struct {
    size_t cursor, limit, changed, shared_bytes, tail_bytes, patch_pages;
} PacketWriter;

static _Thread_local PacketWriter *packet_writer;
static size_t sparse_copy(const void *data, size_t size);""",
)
replace("    native_shared->append_patch_pages += diff->patch_pages;",
        "    packet_writer->patch_pages += diff->patch_pages;")
replace("        diff->patch_at = native_shared->bytes;",
        "        diff->patch_at = packet_writer->cursor;")
replace("    native_shared->shared_append_bytes += bytes;",
        "    packet_writer->shared_bytes += bytes;")
replace("    native_shared->append_tail_bytes += tail;",
        "    packet_writer->tail_bytes += tail;")
replace(
    """    SPARSE_REQUIRE(size <= sizeof native_shared->data - native_shared->bytes);
    size_t at = native_shared->bytes;
    if (size) memcpy(native_shared->data + at, data, size);
    native_shared->bytes += size;""",
    """    size_t at = packet_writer->cursor;
    if (size > packet_writer->limit - at) _exit(97);
    if (size) memcpy(native_shared->data + at, data, size);
    packet_writer->cursor += size;""",
)

start = source.index("static void native_finish(")
table_start = source.index(
    "    for (size_t i = 0; i < DELTA_TABLES; i++) {\n        const SparseBefore *before", start,
)
table_end = source.index("\n\n    if (pack_live_nodes)", table_start)
loop = source[table_start:table_end]
assert loop.endswith("\n    }")
body = indent(dedent(loop.split("\n", 1)[1][:-6]), "    ")
body = body.replace("diff->worker_len = before->array.len;\n        continue;",
                    "diff->worker_len = before->array.len;\n        return;")
body = body.replace("if (policy == SPARSE_CACHE) continue;", "if (policy == SPARSE_CACHE) return;")
body = body.replace("diff->mutations = native_shared->bytes;", "diff->mutations = packet_writer->cursor;")
body = body.replace("diff->appended = native_shared->bytes;", "diff->appended = packet_writer->cursor;")
body = body.replace("native_shared->changed_rows++;", "packet_writer->changed++;")
helper = """static void pack_worker_table(GRef p_ref, GRef c_ref, size_t i) {
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
""" + body + """
}

typedef struct {
    GRef p, c;
    PacketWriter out;
} NodePack;

static void *pack_worker_nodes(void *opaque) {
    NodePack *work = opaque;
    packet_writer = &work->out;
    pack_worker_table(work->p, work->c, T_P_nodes);
    return NULL;
}

"""
source = source[:start] + helper + source[start:table_start] + """    const size_t total_capacity = sizeof native_shared->data;
    // SparseExchange already reserves this address range. Each encoder
    // writes to its own half, and readers use the resulting table offsets.
    const size_t boundary = total_capacity / 2;
    PacketWriter rest = {.cursor = native_shared->bytes, .limit = total_capacity};
    NodePack nodes = {.p = p_ref, .c = c_ref, .out = {.limit = boundary}};
    pthread_t node_packer;
    bool split = independent_complete && !prelude_only &&
                 !worker_access_probe && p->P_jobs > 1 &&
                 getenv("GOOSE_NATIVE_PACK_SPLIT") &&
                 pthread_create(&node_packer, NULL, pack_worker_nodes, &nodes) == 0;
    if (split) {
        SPARSE_REQUIRE(!rest.cursor);
        rest.cursor = boundary;
    }
    packet_writer = &rest;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        if (!split || i != T_P_nodes) pack_worker_table(p_ref, c_ref, i);
    }
    if (split) {
        SPARSE_REQUIRE(pthread_join(node_packer, NULL) == 0);
        native_shared->pack_gap = boundary - nodes.out.cursor;
        rest.changed += nodes.out.changed;
        rest.shared_bytes += nodes.out.shared_bytes;
        rest.tail_bytes += nodes.out.tail_bytes;
        rest.patch_pages += nodes.out.patch_pages;
        fprintf(stderr, "LIVE_WORKER_PACK_SPLIT %zu %zu\\n",
                nodes.out.cursor, rest.cursor - boundary);
    }""" + source[table_end:]

replace("native_shared->node_tags = native_shared->bytes;",
        "native_shared->node_tags = rest.cursor;")
replace("native_shared->syntax_tags = native_shared->bytes;",
        "native_shared->syntax_tags = rest.cursor;")
replace(
    """    native_shared->dirty_pages = (size_t)sparse_dirty;""",
    """    native_shared->bytes = rest.cursor;
    native_shared->changed_rows = rest.changed;
    native_shared->shared_append_bytes = rest.shared_bytes;
    native_shared->append_tail_bytes = rest.tail_bytes;
    native_shared->append_patch_pages = rest.patch_pages;
    packet_writer = NULL;
    native_shared->dirty_pages = (size_t)sparse_dirty;""",
)
replace(
    """            native_shared->bytes,native_shared->dirty_pages,""",
    """            native_shared->bytes - native_shared->pack_gap,native_shared->dirty_pages,""",
)
replace(
    "    size_t packet_pages = populate_read_pages(packet, data_bytes);",
    """    size_t packet_pages;
    if (packet->pack_gap) {
        size_t boundary = sizeof packet->data / 2;
        size_t node_bytes = boundary - packet->pack_gap;
        packet_pages = populate_read_pages(packet, offsetof(SparseExchange, data) + node_bytes);
        packet_pages += populate_read_pages(packet->data + boundary, packet->bytes - boundary);
    } else {
        packet_pages = populate_read_pages(packet, data_bytes);
    }""",
)
args.output.write_text(source)
