import std;
import binary;
import os;

fn main() {
    let raw = args();
    let mode = raw[raw.len - 1];
    var data: u8[>..] = [];
    for i in 65544 { data.push((i*71 + (i >> 7)) as! u8); }
    let b = data[..];
    var sum: u64 = 0;
    if mode == "u32le" {
        for i in 33554432 {
            let at = (i * 13) & 65535;
            sum += binary::u32le(b, at) as u64;
        }
    }
    if mode == "u32be" {
        for i in 33554432 {
            let at = (i * 13) & 65535;
            sum += binary::u32be(b, at) as u64;
        }
    }
    if mode == "u64le" {
        for i in 33554432 {
            let at = (i * 13) & 65535;
            sum += binary::u64le(b, at) as u64;
        }
    }
    if mode == "u64be" {
        for i in 33554432 {
            let at = (i * 13) & 65535;
            sum += binary::u64be(b, at) as u64;
        }
    }
    print(sum);
}
