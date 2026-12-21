struct A { first: i64, second: i64 }
fn effect() -> i64 { print(1); return 1; }
fn main() { print(A { second: effect(), first: effect() }); }
