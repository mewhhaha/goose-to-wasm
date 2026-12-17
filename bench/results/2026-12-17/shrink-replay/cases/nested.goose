fn shrink(a: i64[>..<]&, b: i64[>..<]&) { a.clear(); b.clear(); }
fn again(a: i64[>..<]&, b: i64[>..<]&) { shrink(a, b); shrink(b, a); print(a.len, b.len); }
fn main() {
    var a: i64[>..<] = [1, 2];
    var b: i64[>..<] = [3, 4];
    again(a, b);
}
