#!/usr/bin/env python3
"""Use the existing checked-fact codec for an initOpen receipt catalog."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()
keys, routes = args.helper.read_text().split("/* Catalog routes. */\n")


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "if (g_s9540 == 660704 && cli_receipt_install(g_base, g_s9538, g_s9539, g_s9540)) return;",
    "if (cli_receipt_install(g_base, g_s9538, g_s9539, g_s9540)) return;",
)
replace(
    "static void publish_checkpoint(void) {",
    "static void cli_publish_initopen(GRef p, GRef c);\n"
    "static void publish_checkpoint(void) {",
)
replace(
    """    native_finish(checkpoint_program, checkpoint_checker);
    if (worker_access_stage >= 0) report_worker_access();""",
    """    if (checkpoint_stop == 1028193) cli_publish_initopen(checkpoint_program, checkpoint_checker);
    native_finish(checkpoint_program, checkpoint_checker);
    if (worker_access_stage >= 0) report_worker_access();""",
)
replace(
    "    int64_t flags, type, result, formal_count, effects, returns;\n"
    "    int64_t formal_types[CLI_FORMAL_LIMIT];",
    """    int64_t function, original, token, flags, type, result, formal_count, effects, returns;
    OwnerKey binding_key, signature_key;
    int64_t formal_types[CLI_FORMAL_LIMIT];""",
)
replace(
    "static CliReceipt *cli_receipt;",
    "static CliReceipt *cli_receipt;\n" + keys,
)
replace(
    """    cli_receipt->warnings = first_owner_table(p, c, T_P_warnings).len;
}

static int64_t cli_fact_head(GRef p, GRef c, int table) {""",
    """    cli_receipt->warnings = first_owner_table(p, c, T_P_warnings).len;
    cli_receipt->original = -1;
    cli_receipt->function = CLI_COMPILE_STAGED;
    cli_receipt->token = CLI_FUNCTION_TOKEN;
    cli_open_initopen(cli_receipt);
}

static int64_t cli_fact_head(GRef p, GRef c, int table, int64_t fn) {""",
)
replace(
    """    return CLI_COMPILE_STAGED < lists.len ?
        first_cell64(first_owner_row(lists, CLI_COMPILE_STAGED, 20), 0) : -1;
}

static bool cli_receipt_local_state(GRef p, GRef c) {
    first_OwnerRows env = first_owner_table(p, c, T_C_environment_heads);
    if (CLI_COMPILE_STAGED < env.len &&
        first_cell64(first_owner_row(env, CLI_COMPILE_STAGED, 8), 0) >= 0) return false;""",
    """    return fn < lists.len ? first_cell64(first_owner_row(lists, fn, 20), 0) : -1;
}

static bool cli_receipt_local_state(GRef p, GRef c, int64_t fn) {
    first_OwnerRows env = first_owner_table(p, c, T_C_environment_heads);
    if (fn < env.len && first_cell64(first_owner_row(env, fn, 8), 0) >= 0) return false;""",
)
replace("first_cell64(first_owner_row(needs, i, 16), 0) == CLI_COMPILE_STAGED",
        "first_cell64(first_owner_row(needs, i, 16), 0) == fn")

start = source.index("static bool cli_pack_owner(")
end = source.index("/* Both later workers hold ordinary checker state plus their just-sealed", start)
prefix, codec, suffix = source[:start], source[start:end], source[end:]
source = codec
replace("static bool cli_pack_owner(GRef p, GRef c, CliRoot *root) {",
        "static bool cli_pack_owner(GRef p, GRef c, const CliReceipt *packet, CliRoot *root) {")
replace("static bool cli_pack_root(GRef p, GRef c, first_OwnerRows symbols, int64_t root, CliRoot *out) {",
        """static bool cli_pack_root(GRef p, GRef c, const CliReceipt *packet, first_OwnerRows symbols,
                          int64_t root, CliRoot *out) {""")
replace("cli_pack_owner(p, c, out)", "cli_pack_owner(p, c, packet, out)")
replace(
    """    if (out->type < 0 || out->type >= cli_receipt->type_limit) return false;
    if ((out->flags & 4) && out->owner == CLI_COMPILE_STAGED) {""",
    """    if ((out->flags & 4) && out->owner == packet->function) {""",
)
replace("    if ((out->flags & 2) && root < cli_receipt->symbol_limit) return true;",
        """    if (out->type < 0 || out->type >= packet->type_limit) return false;
    if ((out->flags & 2) && root < packet->symbol_limit) return true;""")
replace(
    """static int cli_capture_compile(GRef p, GRef c) {
    CliReceipt *packet = cli_receipt;""",
    """static int cli_capture(GRef p, GRef c, CliReceipt *packet) {
    const int64_t fn = packet->function;""",
)
replace("    const uint8_t *decl = first_owner_row(nodes, CLI_COMPILE_STAGED, 64);",
        "    const uint8_t *decl = first_owner_row(nodes, fn, 64);")
replace("    if (!cli_receipt_local_state(p, c)) return 2;",
        "    if (!cli_receipt_local_state(p, c, fn)) return 2;")
replace(
    """        first_cell32(decl, 20) != CLI_FUNCTION_TOKEN || packet->type < 0 ||
        packet->type >= packet->type_limit) return 3;""",
    """        first_cell32(decl, 20) != packet->token || packet->type < 0 ||
        packet->type >= types.len || (packet->original < 0 && packet->type >= packet->type_limit))
        return 3;""",
)
replace(
    """    if (first_cell64(signature, 0) != 10 || packet->result < 0 ||
        packet->result >= packet->type_limit) return 4;""",
    """    if (first_cell64(signature, 0) != 10 || packet->result < 0 ||
        packet->result >= types.len || (packet->original < 0 && packet->result >= packet->type_limit))
        return 4;
    if (packet->original >= 0) {
        packet->signature_key = cli_signature_key(p, c, packet, fn);
        if (!packet->signature_key.valid) return 4;
    }""",
)
source = source.replace("cli_fact_head(p, c, T_C_effect_lists)", "cli_fact_head(p, c, T_C_effect_lists, fn)")
source = source.replace("cli_fact_head(p, c, T_C_return_root_lists)", "cli_fact_head(p, c, T_C_return_root_lists, fn)")
source = source.replace("cli_pack_root(p, c, symbols,", "cli_pack_root(p, c, packet, symbols,")
replace("    int reason = cli_capture_compile(p, c);", "    int reason = cli_capture(p, c, cli_receipt);")
for field in ("symbol_limit", "type_limit", "node_limit", "token_limit"):
    source = source.replace(f"cli_receipt->{field}", f"packet->{field}")
replace(
    """static int64_t cli_resolve_root(GRef p, GRef c, first_OwnerRows symbols, const CliRoot *root,
                                const int64_t *formals, int64_t count) {""",
    """static int64_t cli_resolve_root(GRef p, GRef c, first_OwnerRows symbols, const CliRoot *root,
                                const int64_t *formals, int64_t count, int64_t fn, bool keyed) {""",
)
replace(
    """        id = formals[id];
    }
    if (id < 0 || id >= symbols.len) return -3;
    if (!cli_root_matches(first_owner_row(symbols, id, 112), root)) return -3;""",
    """        id = formals[id];
        if (keyed && id >= 0 && id < symbols.len) {
            const uint8_t *s = first_owner_row(symbols, id, 112);
            return first_cell64(s, 56) == fn && first_cell64(s, 32) == root->slot &&
                   first_cell64(s, 0) == root->name && first_cell64(s, 40) == root->flags ? id : -3;
        }
    }
    if (id < 0 || id >= symbols.len) return -3;
    if (!cli_root_matches(first_owner_row(symbols, id, 112), root)) return -3;""",
)
replace(
    """static int cli_apply_compile(int64_t base, GRef p, GRef c) {
    const CliReceipt *packet = cli_receipt;
    if (__atomic_load_n(&packet->status, __ATOMIC_ACQUIRE) != 1) return 1;
    if (!cli_receipt_local_state(p, c)""",
    """static int cli_apply(int64_t base, GRef p, GRef c, int64_t fn, const CliReceipt *packet) {
    if (__atomic_load_n(&packet->status, __ATOMIC_ACQUIRE) != 1) return 1;
    if (!cli_receipt_local_state(p, c, fn)""",
)
replace("(uint8_t *)first_owner_row(nodes, CLI_COMPILE_STAGED, 64);",
        "(uint8_t *)first_owner_row(nodes, fn, 64);")
replace(
    """        type != packet->type || type >= types.len || first_cell32(decl, 20) != CLI_FUNCTION_TOKEN)
        return 3;
    if (packet->result >= types.len ||
        memcmp(packet->signature, first_owner_row(types, type, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH) ||
        memcmp(packet->result_type, first_owner_row(types, packet->result, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH))
        return 4;""",
    """        type < 0 || type >= types.len || first_cell32(decl, 20) != packet->token)
        return 3;
    const bool keyed = packet->original >= 0;
    if (keyed) {
        const OwnerKey signature = cli_signature_key(p, c, packet, fn);
        if (!cli_same_key(&signature, &packet->signature_key)) {
            fprintf(stderr, "LIVE_INITOPEN_SIGNATURE %" PRId64 " %d %u %u\\n",
                    packet->original, signature.valid, signature.count, packet->signature_key.count);
            return 4;
        }
    } else if (type != packet->type || packet->result >= types.len ||
        memcmp(packet->signature, first_owner_row(types, type, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH) ||
        memcmp(packet->result_type, first_owner_row(types, packet->result, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH))
        return 4;""",
)
replace("if (first_cell32(formal, 48) != packet->formal_types[count]) return 5;",
        "if (!keyed && first_cell32(formal, 48) != packet->formal_types[count]) return 5;")
replace("formals, count);\n        if (roots[i]", "formals, count, fn, keyed);\n        if (roots[i]")
replace("checker->C_function_node = CLI_COMPILE_STAGED;", "checker->C_function_node = fn;")
replace("g_t163 row = {CLI_COMPILE_STAGED,", "g_t163 row = {fn,")
replace(
    """static bool cli_receipt_install(int64_t base, GRef p, GRef c, int64_t fn) {
    if (!cli_receipt || !first_cli_speculating || fn != CLI_COMPILE_STAGED) return false;
    int reason = cli_apply_compile(base, p, c);
    fprintf(stderr, "LIVE_CLI_RECEIPT_APPLY %d\\n", reason);
    return reason == 0;
}

""",
    routes + "\n",
)
args.output.write_text(prefix + source + suffix)
