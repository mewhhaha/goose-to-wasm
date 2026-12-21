var calls = 0;
fn next() -> u8 { calls++; return calls as u8; }
fn make(n: i64) -> u8[>..] {
    var xs: u8[>..] = [];
    for i in n { xs.push(next()); }
    return xs;
}
struct Record { data: u8[varint], tail: u8 }
fn main() {
    let a = Record { make(128), 99 };
    print(calls, " ", a.data.len, " ", a.data[127], " ", a.tail);
}
