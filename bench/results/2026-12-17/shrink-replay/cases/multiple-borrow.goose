fn shrink(a: i64[>..<]&) { a.clear(); }
fn other(a: i64[>..<]&) { a.clear(); }
fn both(a: i64[>..<]&, b: i64[>..<]&, pick: bool) {
    var c .= a; if pick { c .= b; }
    shrink(c);
    c.push(9); let kept .= c[0]; other(c); print(kept);
    print(c.len);
}
fn main() {
    var a: i64[>..<] = [1, 2];
    var b: i64[>..<] = [3, 4];
    both(a, b, true);
}
