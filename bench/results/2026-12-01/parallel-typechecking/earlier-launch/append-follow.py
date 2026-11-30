#!/usr/bin/env python3
"""Follow anchored append IDs through the checked node rows in the packet and tails."""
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
    """static BuildAppendIds build_append_ids[O_COUNT];""",
    """static BuildAppendIds build_append_ids[O_COUNT];
typedef struct {
    uint8_t *data, *tags, *present;
    int64_t first, end;
} BuildAppendNodes;
static int64_t *build_anchor_queue;
static size_t build_anchor_count;""",
)
replace(
    """        map->pairs++;
    }
}

static int64_t build_append_id""",
    """        map->pairs++;
        if (domain == O_NODES) build_anchor_queue[build_anchor_count++] = worker;
    }
}

static int64_t build_append_id""",
)
point = "static bool check_build_append_pairs(GRef p, GRef c, BuildNodePair *pairs, size_t count) {"
replace(
    point,
    """static int compare_append_node(const BuildNodePair *pair) {
    bool missing = false, mismatch = false;
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const int domain = build_reference_domain(field, pair->tags);
        const int64_t worker = build_field(pair->worker, field);
        const int64_t ordered = build_field(pair->ordered, field);
        int64_t expected = worker;
        if (domain >= 0 && worker >= 0) {
            expected = worker < build_meta->cut[own_table[domain]] ?
                build_prefix_id(domain, worker) : build_append_id(domain, worker);
            if (expected < 0) { missing = true; continue; }
        }
        if (expected != ordered) mismatch = true;
    }
    return missing ? 2 : mismatch ? 1 : 0;
}

static BuildNodePair build_appended_pair(const BuildAppendNodes *new_nodes,
                                         OwnerRows ordered, int64_t id) {
    if (id < new_nodes->first || id >= new_nodes->end) return (BuildNodePair){0};
    size_t index = (size_t)(id - new_nodes->first);
    if (!new_nodes->present[index]) return (BuildNodePair){0};
    return (BuildNodePair){new_nodes->data + index * sizeof(LiveNode),
                           owner_row(ordered, build_append_id(O_NODES, id), sizeof(LiveNode)),
                           new_nodes->tags[index]};
}

static bool check_build_append_pairs(GRef p, GRef c, BuildNodePair *pairs, size_t count,
                                      const BuildAppendNodes *new_nodes) {""",
)
a = source.index("    for (size_t i = 0; i < count; ++i) build_append_seed(&pairs[i]);")
b = source.index("    for (size_t i = 0; i < DELTA_COUNT(domains); ++i) {", a)
source = source[:a] + """    build_anchor_count = 0;
    build_anchor_queue = malloc(((size_t)(new_nodes->end - new_nodes->first) + 1) *
                                sizeof *build_anchor_queue);
    SPARSE_REQUIRE(build_anchor_queue);
    for (size_t i = 0; i < count; ++i) build_append_seed(&pairs[i]);
    const size_t direct_anchors = build_anchor_count;
    const OwnerRows ordered_nodes = owner_table(p, c, T_P_nodes);
    for (size_t i = 0; i < build_anchor_count; ++i) {
        BuildNodePair pair = build_appended_pair(new_nodes, ordered_nodes, build_anchor_queue[i]);
        if (pair.worker) build_append_seed(&pair);
    }
    size_t inherited[3] = {0}, appended[3] = {0};
    for (size_t i = 0; i < count; ++i) inherited[compare_append_node(&pairs[i])]++;
    for (size_t i = 0; i < build_anchor_count; ++i) {
        BuildNodePair pair = build_appended_pair(new_nodes, ordered_nodes, build_anchor_queue[i]);
        appended[pair.worker ? compare_append_node(&pair) : 2]++;
    }
    free(build_anchor_queue);
    build_anchor_queue = NULL;
    fprintf(stderr, "LIVE_BUILD_APPEND_COMPARE %zu %zu %zu\\n",
            inherited[0], inherited[1], inherited[2]);
    fprintf(stderr, "LIVE_BUILD_APPEND_REACH %zu %zu %zu %zu %zu\\n",
            direct_anchors, build_anchor_count, appended[0], appended[1], appended[2]);
""" + source[b:]
replace(
    """        fprintf(stderr, "LIVE_BUILD_APPEND_MAP %d %" PRId64 " %" PRId64 " %zu %zu\\n",
                domain, map->worker_end - map->cut, map->ordered_end - map->prior,
                map->pairs, map->conflicts);""",
    """        size_t reverse = 0;
        int64_t last = -1;
        for (int64_t j = 0; j < map->worker_end - map->cut; ++j) {
            int64_t id = map->forward[j];
            if (id < 0) continue;
            if (id <= last) reverse++;
            last = id;
        }
        fprintf(stderr, "LIVE_BUILD_APPEND_MAP %d %" PRId64 " %" PRId64 " %zu %zu %zu\\n",
                domain, map->worker_end - map->cut, map->ordered_end - map->prior,
                map->pairs, map->conflicts, reverse);""",
)
replace(
    """    if (pairs) {
        const bool ok = check_build_append_pairs(p, c, pairs, pair_count);
        free(pairs);
        if (!ok) return false;
    }""",
    """    if (pairs) {
        const bool ok = check_build_append_pairs(p, c, pairs, pair_count, &new_nodes);
        free(pairs);
        free(new_nodes.data);
        free(new_nodes.tags);
        free(new_nodes.present);
        if (!ok) return false;
    }""",
)
replace(
    """    BuildNodePair *pairs = NULL;
    size_t pair_count = 0;""",
    """    BuildNodePair *pairs = NULL;
    BuildAppendNodes new_nodes = {0};
    size_t pair_count = 0;""",
)
replace(
    """        SPARSE_REQUIRE(pairs);
    }
    unsigned char page_byte;""",
    """        SPARSE_REQUIRE(pairs);
        new_nodes.first = build_meta->cut[T_P_nodes];
        new_nodes.end = build_meta->worker_end[O_NODES];
        if (new_nodes.first < 0 || new_nodes.end < new_nodes.first) return false;
        size_t count = (size_t)(new_nodes.end - new_nodes.first);
        new_nodes.data = malloc((count + 1) * sizeof(LiveNode));
        new_nodes.tags = malloc(count + 1);
        new_nodes.present = calloc(count + 1, 1);
        SPARSE_REQUIRE(new_nodes.data && new_nodes.tags && new_nodes.present);
    }
    unsigned char page_byte;""",
)
replace(
    """        tails += header.shared_tail;
        uint64_t last = 0;""",
    """        tails += header.shared_tail;
        if (pairs && table == T_P_nodes && header.shared_tail) {
            if (file->first % sizeof(LiveNode) || header.shared_tail % sizeof(LiveNode)) return false;
            const int64_t begin = (int64_t)(file->first / sizeof(LiveNode));
            const int64_t end = begin + (int64_t)(header.shared_tail / sizeof(LiveNode));
            if (begin < new_nodes.first || end > new_nodes.end) return false;
            size_t i = (size_t)(begin - new_nodes.first);
            if (!delta_pread(delta_prepared_tail_fd, new_nodes.data + i * sizeof(LiveNode),
                             header.shared_tail, (off_t)file->offset)) return false;
            memset(new_nodes.present + i, 1, (size_t)(end - begin));
            memcpy(new_nodes.tags + i, build_tail_tags + i, (size_t)(end - begin));
        }
        uint64_t last = 0;""",
)
replace(
    """            if (build_compare_nodes && node_records > DELTA_LIMIT / sizeof(LiveNode)) return false;
            for (int64_t node = start;""",
    """            if (build_compare_nodes && node_records > DELTA_LIMIT / sizeof(LiveNode)) return false;
            if (pairs && end > new_nodes.first) {
                if (end > new_nodes.end) return false;
                int64_t first = start > new_nodes.first ? start : new_nodes.first;
                size_t index = (size_t)(first - new_nodes.first), n = (size_t)(end - first);
                memcpy(new_nodes.data + index * sizeof(LiveNode),
                       rows + (size_t)(first - start) * sizeof(LiveNode), n * sizeof(LiveNode));
                memcpy(new_nodes.tags + index, build_node_tags + first_tag + first - start, n);
                memset(new_nodes.present + index, 1, n);
            }
            for (int64_t node = start;""",
)
replace("static uint8_t *build_node_tags;", "static uint8_t *build_node_tags, *build_tail_tags;")
replace(
    """        SPARSE_REQUIRE(build_node_tags != MAP_FAILED);
    }
    build_meta""",
    """        SPARSE_REQUIRE(build_node_tags != MAP_FAILED);
        if (build_compare_appends) {
            build_tail_tags = mmap(NULL, DELTA_LIMIT / sizeof(LiveNode), PROT_READ | PROT_WRITE,
                                   MAP_SHARED | MAP_ANONYMOUS, -1, 0);
            SPARSE_REQUIRE(build_tail_tags != MAP_FAILED);
        }
    }
    build_meta""",
)
replace(
    """            if (build_compare_appends) owner_lengths(p, c, build_meta->worker_end);
            build_meta->ready_ns""",
    """            if (build_compare_appends) {
                owner_lengths(p, c, build_meta->worker_end);
                const int64_t first = build_meta->cut[T_P_nodes];
                const int64_t end = build_meta->worker_end[O_NODES];
                SPARSE_REQUIRE(end >= first && end - first <= DELTA_LIMIT / sizeof(LiveNode));
                for (int64_t id = first; id < end; ++id) {
                    LiveNode row;
                    memcpy(&row, owner_row(publish_nodes, id, sizeof row), sizeof row);
                    build_tail_tags[id - first] = live_node_tags(&row);
                }
            }
            build_meta->ready_ns""",
)
args.output.write_text(source)
