import model;

// Compiler-internal deterministic multi-core pool interface.
// In plain Goose and Wasm targets these run serially with zero extra imports;
// the native C backend recognizes GP_COMPILER_PARALLEL_MARKER and backs the
// dispatch helpers with native/compiler_parallel.h.

let GP_COMPILER_PARALLEL_MARKER: i64 = 1;

fn gp_native_available() -> bool {
    return false;
}

fn gp_default_jobs() -> i64 {
    return 1;
}

fn gp_barrier() {}

fn gp_spmd_claim(total: i64) -> i64 {
    return -1;
}

fn gp_overlap_wait_copied() {}

// The threads of an SPMD stage take turns at what they share. Lock 1 is for long
// work and is taken before lock 0. A wait gives up lock 0 until another thread wakes all.
fn gp_pool_lock(which: i64) {}
fn gp_pool_unlock(which: i64) {}
fn gp_pool_wait() {}
fn gp_pool_wake() {}
// What this thread wrote is visible to the others before what it writes next.
fn gp_pool_fence() {}
// What this thread reads next is at least as new as what it has read.
fn gp_pool_read_fence() {}

fn gp_file_size(path: const u8[:]) -> i64 {
    return 0;
}

fn gp_grow_tokens(arr: Token[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(Token {}); }
}

fn gp_grow_nodes(arr: Node[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(Node {}); }
}

fn gp_grow_u8(arr: u8[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(0); }
}

// Ask for elements first..stop before they are read. A walk through a large program
// otherwise waits for memory at almost every node.
fn gp_ahead_nodes(arr: const Node[>..]&, first: i64, stop: i64) {}
fn gp_ahead_tokens(arr: const Token[>..]&, first: i64, stop: i64) {}

fn gp_effective_jobs(requested: i64) -> i64 {
    if GP_COMPILER_PARALLEL_MARKER == 0 || !gp_native_available() { return 1; }
    if requested <= 0 {
        var n = gp_default_jobs();
        if n < 1 { n = 1; }
        if n > 16 { n = 16; }
        return n;
    }
    if requested > 32 { return 32; }
    return requested;
}
