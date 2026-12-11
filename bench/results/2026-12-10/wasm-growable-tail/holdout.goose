import os;

fn main() {
    var mode: u8[>..] = [];
    read_stdin(mode);
    if mode.len != 1 { abort("expected one input byte"); }
    var a: u8[>..] = [65, 66, 67];
    var b: u8[>..] = [88, 89, 90];
    let first: const u8& = a[0];
    let prefix: const u8[:] = a[0..3];
    let other: const u8[:] = b[0..3];
    var a_bytes = 1048576;
    var b_bytes = 65536;
    if mode[0] == 'A' { a_bytes = 8388608; }
    if mode[0] == 'L' { a_bytes = 12582912; }
    if mode[0] == 'B' { b_bytes = 8388608; }
    if mode[0] == 'b' { b_bytes = 2097152; }
    var chunk: u8[4096];
    chunk[4095] = 42;
    for _ in 0..(a_bytes / 4096) { a.append(chunk[..]); }
    chunk[4095] = 91;
    for _ in 0..(b_bytes / 4096) { b.append(chunk[..]); }
    print(first, " ", a.len, " ", b.len, " ", a[a.len - 1], " ", b[b.len - 1]);
    write_stdout(prefix);
    write_stdout(other);
}
