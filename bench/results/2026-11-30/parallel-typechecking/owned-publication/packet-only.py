"""Use the dirty-row encoder on the larger probe, without installing the packet."""
from pathlib import Path
import argparse

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("--larger-c", type=Path, required=True)
args = cli.parse_args()

sparse = Path("sparse.c").read_text()
base = Path("native-compiler.c").read_text()
start = base.index("/* Scratch compiler field indices")
end = base.index("/* Linux scratch probe.", start)
header = base[start:end]
sparse = sparse.replace("SPARSE_CAP = 16 *", "SPARSE_CAP = 64 *")
point = "    [T_P_nodes]=1,"
extra = """    [T_P_text]=1,[T_P_tokens]=1,[T_P_builtin_symbols]=1,[T_C_backedges]=1,
    [T_C_name_table]=1,[T_C_link_scopes]=1,[T_C_name_hashes]=1,[T_C_linked]=1,
    [T_C_environments]=1,[T_C_narrowed_variables]=1,[T_C_operation_functions]=1,
    [T_C_render_hooks]=1,[T_P_ident_table]=2,
"""
assert sparse.count(point) == 1
sparse = sparse.replace(point, extra + point)
start = sparse.index("static void native_note_call(")
end = sparse.index("static void native_detach(", start)
sparse = sparse[:start] + sparse[end:]
result = args.larger_c.read_text()


def replace(old, new):
    global result
    assert result.count(old) == 1, old
    result = result.replace(old, new)


point = "/* A child evaluates a real future callee"
replace(point, header + sparse + """
static void report_packet(void) {
    fprintf(stderr,"NATIVE_PACKET %zu %zu %zu %zu %" PRIu64 " %" PRIu64
            " %" PRIu64 " %" PRIu64 " %" PRId64 "\\n",
            native_shared->bytes,native_shared->dirty_pages,
            native_shared->faults,native_shared->changed_rows,
            native_shared->protection_start-native_shared->launch,
            native_shared->work_start-native_shared->protection_start,
            native_shared->work_end-native_shared->work_start,
            native_shared->pack_end-native_shared->work_end,
            (int64_t)native_shared->pack_end - (int64_t)native_shared->demand);
    for (size_t i=0;i<DELTA_TABLES;i++) {
        const SparseDiff *d=&native_shared->tables[i];
        if (sparse_policy[i]==SPARSE_ROWS && (d->count || d->worker_len>sparse_before[i].array.len))
            fprintf(stderr,"NATIVE_SECTION %zu %" PRId64 " %zu %" PRId64 " %" PRId64 "\\n",
                    i,d->count,d->appended - d->mutations,
                    d->worker_len - sparse_before[i].array.len,d->width);
    }
}
""" + point)
point = "        g_cpool_shutdown();\n        look_state.pid = fork();"
replace(point, "        native_start(p, c);\n" + point)
point = "            look_check(base, p, c, look_state.callee, check, look_state.result);"
replace(point, """            native_track();
            if (native_shared) native_shared->work_start = delta_ns();
""" + point + """
            native_finish(p, c);""")
point = "        look_check(base, p, c, target, check, &look_state.predecessor);"
replace(point, "        native_detach();\n" + point)
point = "        look_check(base, p, c, target, check, &look_state.serial);"
replace(point, """        if (native_shared) native_shared->demand = delta_ns();
""" + point + """
        if (native_shared) {
            native_ready();
            report_packet();
            native_close();
        }""")
Path("packet-compiler.c").write_text(result)
