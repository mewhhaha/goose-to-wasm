/* Live transfer of checked node rows for a frozen layout. The ordered
 * checker remains the oracle until the other tables can commit together. */
#define CLI_COUNT(a) (sizeof(a) / sizeof((a)[0]))
typedef struct { uint32_t worker, ordered, count; } CliMapRun;
typedef struct { uint32_t worker, ordered; uint16_t fields; } CliPatchPlan;
typedef struct {
    int32_t first, limit;
    const CliMapRun *runs;
    size_t count;
    int32_t *target;
} CliMap;
#include "late-cli-layout.h"

enum { CLI_NODES, CLI_TYPES, CLI_SYMBOLS, CLI_SCOPES, CLI_TOKENS };
enum { CLI_ALL_FIELDS = (1 << 14) - 1 };
enum { CLI_MEMORY = 1, CLI_ENTRY, CLI_TRANSLATION, CLI_LAYOUT };

typedef struct {
    first_LiveNode before, after;
    uint16_t unknown_before;
} CliNodeEdit;

typedef struct {
    unsigned status;
    uint64_t ready;
    first_LiveNode appended[CLI_ORDERED_LIMIT - CLI_ORDERED_FIRST];
    CliNodeEdit edits[CLI_COUNT(cli_patch_plan)];
} CliNodeTransfer;

static CliNodeTransfer *cli_node_transfer;
static first_LiveNode *cli_staged_nodes;
static bool cli_transfer_audit;

static void cli_transfer_open(void) {
    const char *mode = combined_first_getenv("GOOSE_CLI_TRANSFER");
    if (!mode) return;
    if (strcmp(mode, "audit") && strcmp(mode, "pack")) return;
    cli_transfer_audit = !strcmp(mode, "audit");
    uint64_t start = first_delta_ns();
    void *packet = mmap(NULL, sizeof(CliNodeTransfer), PROT_READ | PROT_WRITE,
                        MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (packet == MAP_FAILED) return;
    for (size_t d = 0; d < CLI_COUNT(cli_node_maps); ++d) {
        CliMap *map = &cli_node_maps[d];
        size_t bytes = (size_t)(map->limit - map->first) * sizeof *map->target;
        map->target = malloc(bytes);
        if (!map->target) {
            for (size_t k = 0; k < d; ++k) {
                free(cli_node_maps[k].target);
                cli_node_maps[k].target = NULL;
            }
            munmap(packet, sizeof(CliNodeTransfer));
            return;
        }
        memset(map->target, 0xff, bytes);
        for (size_t k = 0; k < map->count; ++k) {
            const CliMapRun *run = &map->runs[k];
            SPARSE_REQUIRE(run->worker >= (uint32_t)map->first &&
                           run->worker + run->count <= (uint32_t)map->limit);
            int32_t *to = map->target + run->worker - map->first;
            for (uint32_t i = 0; i < run->count; ++i) to[i] = run->ordered + i;
        }
    }
    cli_node_transfer = packet;
    fprintf(stderr, "LIVE_CLI_TRANSFER_LAYOUT %" PRIu64 " %zu\n",
            first_delta_ns() - start, sizeof(CliNodeTransfer));
}

static int64_t cli_translate_id(int domain, int64_t id, unsigned field, uint16_t *missing) {
    const CliMap *map = &cli_node_maps[domain];
    if (id < map->first) return id;
    if (id < map->limit) {
        const int32_t result = map->target[id - map->first];
        if (result >= 0) return result;
    }
    *missing |= 1U << field;
    return id;
}

static uint16_t cli_translate_node(first_LiveNode *out, const first_LiveNode *row,
                                   first_OwnerRows nodes, first_OwnerRows types,
                                   uint16_t fields, bool before) {
    *out = *row;
    const int kind = row->kind;
    int symbol = CLI_SYMBOLS;
    if (kind == first_NK_BREAK || kind == first_NK_CONTINUE) {
        symbol = CLI_NODES;
    } else if (row->symbol >= 0 && row->symbol < nodes.len &&
               (kind == first_NK_NAME || kind == first_NK_MEMBER || kind == first_NK_RECORD ||
                kind == first_NK_BINDING || kind == first_NK_SELF)) {
        const uint8_t *target = first_owner_row(nodes, row->symbol, sizeof *row);
        int target_kind = first_cell32(target, offsetof(first_LiveNode, kind));
        if (target_kind == first_NK_FIELD && (kind == first_NK_MEMBER || kind == first_NK_SELF ||
            (kind == first_NK_BINDING && row->scope < 0 && row->right >= 0))) symbol = CLI_NODES;
        if (target_kind == first_NK_VARIANT && (kind == first_NK_RECORD ||
            (kind == first_NK_NAME && (row->flags & 256) && row->integer == first_cell64(target, 0) &&
             row->type >= 0 && row->type < types.len &&
             first_cell64(first_owner_row(types, row->type, 173), 0) == 9))) symbol = CLI_NODES;
    }
    const int aux = kind == first_NK_UNARY || kind == first_NK_BINARY || kind == first_NK_LOOP ||
                    kind == first_NK_ARM || kind == first_NK_FUNCTION_VALUE ? CLI_TYPES : CLI_NODES;
    int scope = CLI_SCOPES;
    if (kind == first_NK_NAME && row->aux == 1 && !row->flags && row->type < 0 && row->scope >= 0)
        scope = CLI_TOKENS;
    if (before && row->scope >= CLI_ORDERED_SCOPES &&
        row->scope < cli_node_maps[CLI_TOKENS].first) scope = CLI_TOKENS;
    uint16_t missing = 0;
#define TRANSFER(field, domain, bit) \
    if (fields & (1U << (bit))) out->field = cli_translate_id(domain, row->field, bit, &missing)
    if ((kind == first_NK_NAME || kind == first_NK_TYPE_NAME) && row->aux >= 0) {
        TRANSFER(integer, CLI_TOKENS, 0);
    }
    TRANSFER(token, CLI_TOKENS, 3);
    TRANSFER(first, CLI_NODES, 4);
    TRANSFER(last, CLI_NODES, 5);
    TRANSFER(next, CLI_NODES, 6);
    TRANSFER(left, CLI_NODES, 7);
    TRANSFER(right, CLI_NODES, 8);
    TRANSFER(third, CLI_NODES, 9);
    TRANSFER(type, CLI_TYPES, 10);
    TRANSFER(symbol, symbol, 11);
    TRANSFER(scope, scope, 12);
    TRANSFER(aux, aux, 13);
#undef TRANSFER
    return missing;
}

static bool cli_same_entry(GRef p, GRef c, bool worker) {
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows scopes = first_owner_table(p, c, T_C_scopes);
    return nodes.width == sizeof(first_LiveNode) &&
           nodes.len == (worker ? CLI_WORKER_FIRST : CLI_ORDERED_FIRST) &&
           scopes.len == (worker ? CLI_WORKER_SCOPES : CLI_ORDERED_SCOPES) &&
           checker->C_function_node == (worker ? CLI_WORKER_OWNER : CLI_ORDERED_OWNER) &&
           checker->C_need_path == (worker ? CLI_WORKER_PATH : CLI_ORDERED_PATH);
}

static void cli_transfer_reject(unsigned reason, size_t index, unsigned mask) {
    fprintf(stderr, "LIVE_CLI_TRANSFER_REJECT %u %zu %u\n", reason, index, mask);
}

static void cli_transfer_before(GRef p, GRef c) {
    if (!cli_node_transfer) return;
    const uint64_t start = first_delta_ns();
    const bool worker = first_cli_speculating;
    if (!cli_same_entry(p, c, worker)) {
        cli_transfer_reject(CLI_ENTRY, worker, 0);
        return;
    }
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    if (worker) {
        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *row = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *row);
            CliNodeEdit *edit = &cli_node_transfer->edits[i];
            edit->unknown_before = cli_translate_node(&edit->before, row, nodes, types, plan->fields, true);
        }
        __atomic_store_n(&cli_node_transfer->status, 1, __ATOMIC_RELAXED);
        fprintf(stderr, "LIVE_CLI_TRANSFER_CAPTURE %" PRIu64 "\n", first_delta_ns() - start);
        return;
    }
    if (__atomic_load_n(&cli_node_transfer->status, __ATOMIC_ACQUIRE) != 2) {
        fputs("LIVE_CLI_TRANSFER_LATE\n", stderr);
        return;
    }
    first_LiveNode *staged = malloc(CLI_COUNT(cli_patch_plan) * sizeof *staged);
    if (!staged) {
        cli_transfer_reject(CLI_MEMORY, 0, 0);
        return;
    }
    for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
        const CliPatchPlan *plan = &cli_patch_plan[i];
        const CliNodeEdit *edit = &cli_node_transfer->edits[i];
        const first_LiveNode *row = (const first_LiveNode *)first_owner_row(nodes, plan->ordered, sizeof *row);
        staged[i] = *row;
        for (unsigned rem = plan->fields; rem; rem &= rem - 1) {
            unsigned bit = __builtin_ctz(rem);
            size_t offset = first_live_fields[bit].offset;
            size_t width = first_live_fields[bit].width;
            const uint8_t *live = (const uint8_t *)row + offset;
            const uint8_t *before = (const uint8_t *)&edit->before + offset;
            const uint8_t *after = (const uint8_t *)&edit->after + offset;
            if (!memcmp(live, after, width)) continue;
            if ((edit->unknown_before & (1U << bit)) || memcmp(live, before, width)) {
                cli_transfer_reject(CLI_ENTRY, plan->ordered, 1U << bit);
                free(staged);
                return;
            }
            memcpy((uint8_t *)&staged[i] + offset, after, width);
        }
    }
    cli_staged_nodes = staged;
    fprintf(stderr, "LIVE_CLI_TRANSFER_STAGED %" PRId64 " %" PRIu64 " %zu %d\n",
            (int64_t)(start - cli_node_transfer->ready), first_delta_ns() - start,
            CLI_COUNT(cli_patch_plan), CLI_ORDERED_LIMIT - CLI_ORDERED_FIRST);
}

static void cli_transfer_after(GRef p, GRef c) {
    if (!cli_node_transfer) return;
    uint64_t start = first_delta_ns();
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    if (first_cli_speculating) {
        if (__atomic_load_n(&cli_node_transfer->status, __ATOMIC_RELAXED) != 1) return;
        if (nodes.len != CLI_WORKER_LIMIT) {
            cli_transfer_reject(CLI_LAYOUT, nodes.len, 0);
            return;
        }
        first_OwnerRows types = first_owner_table(p, c, T_P_types);
        for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
            const CliPatchPlan *plan = &cli_patch_plan[i];
            const first_LiveNode *from = (const first_LiveNode *)first_owner_row(nodes, plan->worker, sizeof *from);
            uint16_t mask = cli_translate_node(&cli_node_transfer->edits[i].after, from, nodes,
                                               types, plan->fields, false);
            if (mask) {
                cli_transfer_reject(CLI_TRANSLATION, plan->worker, mask);
                return;
            }
        }
        for (size_t k = 0; k < CLI_COUNT(cli_append_plan); ++k) {
            const CliMapRun *run = &cli_append_plan[k];
            for (uint32_t i = 0; i < run->count; ++i) {
                const first_LiveNode *from = (const first_LiveNode *)first_owner_row(nodes, run->worker + i, sizeof *from);
                first_LiveNode *to = cli_node_transfer->appended + run->ordered + i - CLI_ORDERED_FIRST;
                uint16_t mask = cli_translate_node(to, from, nodes, types, CLI_ALL_FIELDS, false);
                if (mask) {
                    cli_transfer_reject(CLI_TRANSLATION, run->worker + i, mask);
                    return;
                }
            }
        }
        cli_node_transfer->ready = first_delta_ns();
        __atomic_store_n(&cli_node_transfer->status, 2, __ATOMIC_RELEASE);
        fprintf(stderr, "LIVE_CLI_TRANSFER_PUBLISHED %" PRIu64 "\n", cli_node_transfer->ready - start);
        return;
    }
    if (!cli_staged_nodes) return;
    if (cli_transfer_audit) {
        size_t mismatches = 0, bad_append = 0;
        if (nodes.len == CLI_ORDERED_LIMIT) {
            const uint8_t *after = first_owner_row(nodes, CLI_ORDERED_FIRST, sizeof(first_LiveNode));
            bad_append = memcmp(after, cli_node_transfer->appended, sizeof cli_node_transfer->appended) != 0;
            for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i) {
                const uint8_t *row = first_owner_row(nodes, cli_patch_plan[i].ordered, sizeof(first_LiveNode));
                if (memcmp(row, &cli_staged_nodes[i], sizeof(first_LiveNode))) ++mismatches;
            }
        }
        fprintf(stderr, "LIVE_CLI_TRANSFER_AUDIT %" PRId64 " %zu %zu %" PRIu64 "\n",
                nodes.len, mismatches, bad_append, first_delta_ns() - start);
    }
    free(cli_staged_nodes);
    cli_staged_nodes = NULL;
}
