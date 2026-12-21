struct Stack { n: i64, items: i64[>..<] }
enum E { A { stack: Stack } }
fn mutate(p: E.A&) { p.stack.items.push(2); }
fn main() { var e = E.A { Stack {0, [1]} }; mutate(e); print(e.stack.items); }
