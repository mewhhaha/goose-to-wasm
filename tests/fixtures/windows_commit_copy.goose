// Goose #619. Check every byte after a 125-byte file read, copies across
// multiple data-stack commit chunks, and appending a slice of the same array.
import os;
fn main() {
    var data: u8[>..] = [];
    for i in 125 { data.push((i + 1) as u8); }
    let path = "goose-copy-619.bin";
    if !write_file(path, data) { print("write failed"); return; }
    var buf: u8[>..] = [];
    let ok = read_file(path, buf);
    if !delete_file(path) || !ok || buf.len != 125 { print("read failed"); return; }
    var out: u8[>..] = [];
    for i in 20000 { out.append(buf); }
    out.append(out[..]);
    for v, i in out {
        if v != (i % 125 + 1) as u8 { print("wrong byte ", i); return; }
    }
    print(buf.len, " ", out.len);
}
