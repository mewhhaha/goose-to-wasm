#!/usr/bin/env python3
"""Enable installation of a complete live CLI packet on the pinned input."""
import argparse
from pathlib import Path
import re


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


cache = (Path(__file__).resolve().parents[5] / "selfhost/cache.goose").read_text()
constants = re.findall(r"0x[0-9a-f]{8}", cache.split("let CACHE_SHA256_K", 1)[1].split("];", 1)[0])
assert len(constants) == 64
helper = Path(__file__).with_name("install.c").read_text().replace("CLI_SHA_CONSTANTS", ", ".join(constants))
anchor = "static void cli_transfer_before(GRef p, GRef c) {"
replace(anchor, helper + "\n" + anchor)
replace("        cli_core_worker_entry(p, c);", "        cli_core_worker_entry(p, c);\n        cli_install_worker_entry(c);")
replace("    cli_core_stage(p, c);", "    cli_core_stage(p, c);\n    cli_install_stage(p, c);")
replace("        cli_core_worker_done(p, c);", "        cli_core_worker_done(p, c);\n        cli_install_worker_done(p, c);")
replace("    cli_core_open();", "    cli_core_open();\n    cli_install_open(p, c);")
replace("static void first_cli_exit(FirstCliStamp *stamp);", "static void first_cli_exit(FirstCliStamp *stamp);\n"
        "static int64_t cli_install_commit(GRef p, GRef c, int64_t target, GRef bindings, int64_t token);")
replace("    first_cli_enter(g_s8797, g_s8798, g_s8799, g_s8800, g_s8801);\n",
        "    first_cli_enter(g_s8797, g_s8798, g_s8799, g_s8800, g_s8801);\n"
        "int64_t cli_result = cli_install_commit(g_s8797, g_s8798, g_s8799, g_s8800, g_s8801);\n"
        "if (cli_result >= 0) { cli_stamp.start = 0; return cli_result; }\n")
replace("static void cli_pair_join(pid_t worker);", "static void cli_pair_join(pid_t worker);\n"
        "static void cli_install_hash(GRef p, GRef c);")
replace("    first_delta_child = 1;\n    first_owner_enter('W');\n    for (int end = 0; end < 2; ++end) {",
        "    first_delta_child = 1;\n    if (!checking_prepare) cli_install_hash(p, c);\n"
        "    first_owner_enter('W');\n    for (int end = 0; end < 2; ++end) {")
replace("    delta_child = 1;\n    owner_enter('W');\n    for (int end = 0; end < 2; ++end) {",
        "    delta_child = 1;\n    if (!checking_prepare) cli_install_hash(p, c);\n"
        "    owner_enter('W');\n    for (int end = 0; end < 2; ++end) {")
# Other worker processes also write to stderr. Keep the short legacy
# dependency records atomic so their numeric tails cannot become warnings.
for prefix, packet in (("", "PeerPacket"), ("first_", "first_PeerPacket")):
    header = f"static void {prefix}peer_print_packet(const char *name, const {packet} *packet) {{"
    replace(header, header + r'''
    if (packet->count >= 0 && packet->count <= 16) {
        char line[512];
        int n = snprintf(line, sizeof line, "PEER_%s %" PRId64, name, packet->reason);
        if (n <= 0 || (size_t)n >= sizeof line - 1) return;
        for (int64_t j = 0; j < packet->count; ++j) {
            int m = snprintf(line + n, sizeof line - n, " %" PRId64, packet->words[j]);
            if (m <= 0 || (size_t)m >= sizeof line - (size_t)n - 1) return;
            n += m;
        }
        line[n++] = '\n';
        ssize_t sent;
        do { sent = write(STDERR_FILENO, line, (size_t)n); } while (sent < 0 && errno == EINTR);
        return;
    }''')
args.output.write_text(source)
