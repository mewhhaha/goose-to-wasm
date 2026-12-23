import std;
fn main() {
    var a: u8[>..] = []; a.resize(1000000, 7); var b: u8[>..] = []; b.resize(1000000, 0); var t = 0;
    for i in 0..2000 { b[..].copy_from(a[..]); a[i] = b[i + 1] + 1; }
    for i in 0..200 { var e: f64[>..] = []; e.resize(200000 + i, 1.5); t += e.len; }
    print(b[1999], " ", t);
}
