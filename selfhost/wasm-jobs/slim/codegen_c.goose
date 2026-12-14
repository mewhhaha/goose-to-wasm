import model;

// Wasm-only slim stub replacing selfhost/codegen_c.goose when built with
// `selfhost/wasm-jobs/build.py --slim`.

fn generate_c(p: Program&, out: u8[>..]&) {
    diagnose_at(p, 0, 0, 0, "c: slim Wasm-only build does not include the C backend");
}

fn generate_c_split(p: Program&, out: u8[>..]&, split_dir: const u8[:], requested_units: i64) -> bool {
    diagnose_at(p, 0, 0, 0, "c: slim Wasm-only build does not include the C backend");
    return false;
}

fn generate_c_runtime(out: u8[>..]&) {
    out.append("/* slim Wasm-only build does not include the C runtime */\n");
}

fn generate_c_header(p: Program&, out: u8[>..]&) {
    diagnose_at(p, 0, 0, 0, "c: slim Wasm-only build does not include the C backend");
}

fn cc_speculate_static_globals(p: Program&) -> bool {
    return false;
}

fn cc_verify_static_globals(p: Program&) -> bool {
    return true;
}
