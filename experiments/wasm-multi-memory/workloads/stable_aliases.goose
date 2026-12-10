import os;

fn main() {
    var a: i64[>..] = [17, 29, 42];
    let kept: const i64& = a[0];
    let slice: const i64[:] = a[0..3];
    var b: i64[>..] = [14, 11, 12];
    for i in 0..1048576 {
        a.push(i);
        if i < 131072 { b.push(i - 3); }
    }
    copy_from(b[0..3], slice);
    // Host reserve writes into another memory. Pass those bytes back to the host.
    var bytes: u8[>..] = [];
    if !read_file("experiments/wasm-multi-memory/workloads/host_input.txt", bytes) { abort("missing fixture"); }
    print(kept, " ", slice[1], " ", b[2], " ", a[a.len - 1]);
    write_stdout(bytes[..]);
}
