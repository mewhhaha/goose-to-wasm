struct Big { n: u8, data: u8[4096] }
struct Small { flag: bool, v: u32, bias: i16 }
struct Padded { a: u8, pad, b: i32 }
extern fn poison(p: Padded&);
extern fn swap_big(b: Big) -> Big;
extern fn inspect(s: Small, slice: u16[:], ref: u8&) -> Small;
extern fn build(out: u8[>..]&);
var unrelated: i64 = 123;
fn main() {
    var x1 = Padded { 7, 42 };
    var x2 = x1;
    poison(x2);
    assert(x1 == x2);
    x1.b++;
    assert(x1 != x2);
    var b = Big { 3, [4;4096] };
    let other = swap_big(b);
    print(other.n, " ", other.data[4095], " ", b.n);
    var bytes:u8[3] = [90, 8, 92];
    var words:u16[4] = [91, 1, 257, 93];
    let x = inspect(Small { true, 0x01020304, -2 }, words[1..3], bytes[1]);
    assert(bytes[0] == 90 && bytes[2] == 92);
    assert(words[0] == 91 && words[3] == 93);
    print(x.flag, " ", x.v, " ", x.bias, " ", bytes[1], " ", words[2]);
    var s = str("pre");
    build(s);
    s.push(33);
    var empty: u8[>..] = [];
    build(empty);
    assert(unrelated == 123 && bytes[1] == 7 && words[2] == 19);
    print(s, " ", empty);
}
