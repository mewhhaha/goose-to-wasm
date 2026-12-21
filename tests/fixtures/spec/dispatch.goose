enum E { A, B }
fn f(a: E.A, b: E.A) {}
fn f(a: E.A, b: E.B) {}
fn f(a: E.B, b: E.A) {}
fn f(a: E.B, b: E.B) {}
fn both(a: E, b: E) { f(a, b); }
fn main() { both(E.A, E.B); }
