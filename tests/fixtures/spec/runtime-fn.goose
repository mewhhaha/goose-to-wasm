fn a(n: i64) -> i64 { return n; }
fn b(n: i64) -> i64 { return -n; }
fn call<F>() { print(F(1)); }
fn main() { call(if true { a } else { b }); }
