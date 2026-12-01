#!/usr/bin/env python3
"""Stage small body-local index records beside the other packet encoders."""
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


replace("    size_t patch_at, patch_pages, index_rows;",
        "    size_t patch_at, patch_pages, index_rows, index_data;")
replace("    size_t cursor, limit, changed, shared_bytes, tail_bytes, patch_pages;",
        "    size_t cursor, limit, changed, shared_bytes, tail_bytes, patch_pages;\n    uint8_t *temporary;")
replace("static bool publish_index_tails, publish_index_bounds;",
        "static bool publish_index_tails, publish_index_bounds, async_index_tails;")
replace("    diff->indexed_tail = true;\n    SPARSE_REQUIRE(end - 1",
        "    diff->indexed_tail = true;\n    diff->index_data = packet_writer->cursor;\n    SPARSE_REQUIRE(end - 1")
replace("""    if (size) memcpy(native_shared->data + at, data, size);""",
        """    uint8_t *out = packet_writer->temporary ? packet_writer->temporary : native_shared->data;
    if (size) memcpy(out + at, data, size);""")
replace("""            if (worker_index_tail(i))
                pack_index_tail(i, extra, before->array.len, array.len, diff);
            else if (!shared_append_publish""",
        """            if (worker_index_tail(i)) {
                if (!async_index_tails) pack_index_tail(i, extra, before->array.len, array.len, diff);
            } else if (!shared_append_publish""")
needle = "static void native_finish(GRef p_ref, GRef c_ref) {"
replace(needle, Path(__file__).with_name("encode.c").read_text() + "\n\n" + needle)
replace("""    pthread_t node_packer;
    bool split = independent_complete""",
        """    IndexTailEncoder index_encoder = {.p = p_ref, .c = c_ref};
    pthread_t index_packer, node_packer;
    async_index_tails = publish_index_tails && p->P_jobs > 2 &&
                         getenv("GOOSE_NATIVE_BODY_INDEX_ENCODE") &&
                         pthread_create(&index_packer, NULL, encode_index_tails, &index_encoder) == 0;
    bool split = independent_complete""")
replace("""    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;""",
        """    if (async_index_tails) {
        SPARSE_REQUIRE(pthread_join(index_packer, NULL) == 0);
        publish_encoded_indexes(&index_encoder);
    }

    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;""")
replace("""                   diff->appended <= native_shared->bytes &&
                   diff->index_rows <= (native_shared->bytes - diff->appended) / record);
    const uint8_t *log = native_shared->data + diff->appended;""",
        """                   diff->index_data >= diff->appended && diff->index_data <= native_shared->bytes &&
                   diff->index_rows <= (native_shared->bytes - diff->index_data) / record);
    const uint8_t *log = native_shared->data + diff->index_data;""")
args.output.write_text(source)
