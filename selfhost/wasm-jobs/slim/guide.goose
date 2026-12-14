import os;

// Wasm-only slim stub replacing selfhost/guide.goose when built with
// `selfhost/wasm-jobs/build.py --slim`.

fn driver_guide(version: const u8[:], arguments: u8[:][:]) -> i64 {
    write_stderr("goosew: guide docs are omitted in the slim Wasm-only build\n");
    return 1;
}
