import std;

fn pairs<T>(a: T, b: T) {
    assert(b * (a / b) + rem(a, b) == a);
    assert(b * div_euclid(a, b) + a % b == a);
}
fn joined(c: bool) -> f64 {
    let n = loop { if c { break 1; } break 2.5; };
    return n;
}
fn mark(var count: i64&, n: i64) -> i64 { count++; return n; }
fn main() {
    pairs<i8>(-19, 3); pairs<i16>(-19, -3);
    pairs<i32>(19, -3); pairs<i64>(-19, 3);
    pairs<u8>(19, 3); pairs<u16>(19, 3);
    pairs<u32>(19, 3); pairs<u64>(19, 3);
    var calls = 0;
    for i in mark(calls, 5)..mark(calls, 2) { print(i); }
    print(calls, " ", joined(true), " ", joined(false));
    print(4 & 1 << 2 != 0, " ", 1 + 2 * 3 << 1, " ", 5 ^ 2 & 1);
    // A warning that the comparison is decided must preserve its effects.
    print((mark(calls, 1) as u8) <= 255, " ", calls);
}
