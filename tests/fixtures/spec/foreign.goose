struct Big { n: u8, data: u8[4096] }
struct Small { flag: bool, v: u32, bias: i16 }
struct Padded { a: u8, pad, b: i32 }
extern fn poison(p: Padded&);
extern fn swap_big(b: Big) -> Big;
extern fn inspect(s: Small, slice: u16[:], ref: u8&) -> Small;
extern fn build(out: u8[>..]&);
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
    var n: u8 = 8;
    var words:u16[2] = [1, 257];
    let x = inspect(Small { true, 0x01020304, -2 }, words, n);
    print(x.flag, " ", x.v, " ", x.bias, " ", n, " ", words[1]);
    var s = str("pre");
    build(s);
    s.push(33);
    var empty: u8[>..] = [];
    build(empty);
    print(s, " ", empty);
}
