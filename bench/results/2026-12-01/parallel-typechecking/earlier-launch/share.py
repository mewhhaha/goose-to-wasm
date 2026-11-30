#!/usr/bin/env python3
"""Send the early body packet and the second worker's canonical ID map to the coordinator."""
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


point = "static bool inherited_active(GRef p, GRef c, int64_t function) {"
replace(point, Path(__file__).with_name("share.c").read_text() + "\n" + point)
replace("static int delta_tail_fd = -1;", "static int delta_tail_fd = -1, delta_prepared_tail_fd = -1;")
replace(
    """    delta_tail_fd = memfd_create("goose-build-body", MFD_CLOEXEC);
    if (delta_tail_fd < 0) return;""",
    """    delta_tail_fd = delta_prepared_tail_fd >= 0 ? delta_prepared_tail_fd :
                    memfd_create("goose-build-body", MFD_CLOEXEC);
    if (delta_tail_fd < 0) return;""",
)
replace(
    """    delta_shared = mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(delta_shared != MAP_FAILED);
    plan_delta_tails();
    map_worker_delta_tails();""",
    """    delta_shared = build_share ? build_packet : mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(delta_shared != MAP_FAILED);
    plan_delta_tails();
    if (build_share) {
        for (size_t i = 0; i < DELTA_TABLES; ++i)
            build_meta->cut[i] = delta_before[i].table.count;
        memcpy(build_meta->tails, delta_tails, sizeof delta_tails);
    }
    map_worker_delta_tails();""",
)
replace(
    """        delta_pack(g_address(p), g_address(c));
        fprintf(stderr, "LIVE_BUILD_BODY_PACKET""",
    """        delta_pack(g_address(p), g_address(c));
        if (build_share) {
            build_meta->ready_ns = delta_ns();
            __atomic_store_n(&build_packet->valid, 1, __ATOMIC_RELEASE);
        }
        fprintf(stderr, "LIVE_BUILD_BODY_PACKET""",
)
replace(
    """        start_complete_worker(base, p, c, check);
        if (!ordered_prelude_mode)""",
    """        create_build_packet();
        start_complete_worker(base, p, c, check);
        if (!ordered_prelude_mode)""",
)
replace(
    """        stream_forget_map();
        if (!build_peer_mode) peer_complete();""",
    """        if (stream_stage == 1 && install_mode == 2) keep_build_prefix_maps(p, c);
        stream_forget_map();
        if (!build_peer_mode) peer_complete();""",
)
replace(
    """        reap_build_complete_owner();
        return -1;
    }
    if (!lease_mode)""",
    """        reap_build_complete_owner();
        if (build_share && !inspect_build_packet(p, c, work.began))
            fputs("LIVE_BUILD_SHARED_REJECT\\n", stderr);
        return -1;
    }
    if (!lease_mode)""",
)
replace(
    """static void delta_write_range(DeltaTable *table, const unsigned char *data, uint64_t offset, uint64_t size) {""",
    """static int delta_build_tag_rows;
static size_t delta_packet_table;
static void note_build_node_rows(const unsigned char *data, size_t size);

static void delta_write_range(DeltaTable *table, const unsigned char *data, uint64_t offset, uint64_t size) {""",
)
replace(
    """    DeltaRange range = {offset, size};
    delta_append(&range, sizeof range);""",
    """    DeltaRange range = {offset, size};
    if (delta_build_tag_rows && delta_packet_table == 4) note_build_node_rows(data + offset, size);
    delta_append(&range, sizeof range);""",
)
replace(
    """        DeltaTable table = delta_table(current);
        size_t at = delta_write_at;""",
    """        DeltaTable table = delta_table(current);
        delta_packet_table = i;
        size_t at = delta_write_at;""",
)
replace(
    """        delta_pack(g_address(p), g_address(c));
        if (build_share) {""",
    """        if (build_compare_nodes) {
            publish_nodes = owner_table(p, c, T_P_nodes);
            publish_types = owner_table(p, c, T_P_types);
            delta_build_tag_rows = 1;
        }
        delta_pack(g_address(p), g_address(c));
        if (build_share) {""",
)
args.output.write_text(source)
