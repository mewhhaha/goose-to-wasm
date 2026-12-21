struct A { x: i64? }
fn main() { var a = A { null }; if a.x { print(a.x + 1); } }
