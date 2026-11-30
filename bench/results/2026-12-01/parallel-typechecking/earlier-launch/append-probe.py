#!/usr/bin/env python3
"""Compare append-ID anchors against the ordered build as a relocation oracle."""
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


replace(
    """    int64_t cut[DELTA_TABLES];
    BodyTail tails[DELTA_TABLES];""",
    """    int64_t cut[DELTA_TABLES], ordered_start[O_COUNT], worker_end[O_COUNT];
    BodyTail tails[DELTA_TABLES];""",
)
point = "static bool inspect_build_packet(GRef p, GRef c, uint64_t demanded) {"
replace(point, Path(__file__).with_name("append-probe.c").read_text() + "\n" + point)
replace(
    """    const OwnerRows ordered_nodes = owner_table(p, c, T_P_nodes);
    unsigned char page_byte;""",
    """    const OwnerRows ordered_nodes = owner_table(p, c, T_P_nodes);
    BuildNodePair *pairs = NULL;
    size_t pair_count = 0;
    if (build_compare_appends) {
        pairs = malloc((DELTA_LIMIT / sizeof(LiveNode)) * sizeof *pairs);
        SPARSE_REQUIRE(pairs);
    }
    unsigned char page_byte;""",
)
replace(
    """                LiveNode view;
                memcpy(&view, rows + (size_t)(node - start) * 64, sizeof view);
                if (!rebase_build_node(&view, build_node_tags[first_tag + node - start])) {
                    node_unmapped++;
                    continue;
                }
                const uint8_t *expected = owner_row(ordered_nodes, canonical, 64);""",
    """                LiveNode view;
                const uint8_t *original = rows + (size_t)(node - start) * 64;
                const uint8_t *expected = owner_row(ordered_nodes, canonical, 64);
                const uint8_t tags = build_node_tags[first_tag + node - start];
                if (pairs) pairs[pair_count++] = (BuildNodePair){original, expected, tags};
                memcpy(&view, original, sizeof view);
                if (!rebase_build_node(&view, tags)) {
                    node_unmapped++;
                    continue;
                }""",
)
replace(
    """    // A translated inherited row also needs a canonical slot in the
    // coordinator's installed stage-two state.""",
    """    if (pairs) {
        const bool ok = check_build_append_pairs(p, c, pairs, pair_count);
        free(pairs);
        if (!ok) return false;
    }
    // A translated inherited row also needs a canonical slot in the
    // coordinator's installed stage-two state.""",
)
# The flag is read once in the coordinator, before any worker forks.
replace(
    """static bool build_share, build_compare_nodes;""",
    """static bool build_share, build_compare_nodes, build_compare_appends;""",
)
replace("\nstatic bool build_compare_appends;\n", "\n")
replace(
    """    build_compare_nodes = getenv("GOOSE_NATIVE_BUILD_COMPARE_NODES") != NULL;""",
    """    build_compare_appends = getenv("GOOSE_NATIVE_BUILD_COMPARE_APPENDS") != NULL;
    build_compare_nodes = build_compare_appends || getenv("GOOSE_NATIVE_BUILD_COMPARE_NODES") != NULL;""",
)
replace(
    """        if (build_share) {
            build_meta->ready_ns = delta_ns();""",
    """        if (build_share) {
            if (build_compare_appends) owner_lengths(p, c, build_meta->worker_end);
            build_meta->ready_ns = delta_ns();""",
)
replace(
    """        const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
        LookWork work = {0};
        look_check(base, p, c, target, check, &work);""",
    """        const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
        if (build_compare_appends) owner_lengths(p, c, build_meta->ordered_start);
        LookWork work = {0};
        look_check(base, p, c, target, check, &work);""",
)
args.output.write_text(source)
