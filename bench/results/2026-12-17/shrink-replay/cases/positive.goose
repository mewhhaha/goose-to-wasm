var first:  i64[>..<] = [1, 2];
var second: i64[>..<] = [3, 4];
fn empty_one() { first.clear(); }
fn empty_two() { second.clear(); }
fn one() { empty_one(); empty_two(); }
fn two() { empty_two(); empty_one(); }
fn both() { one(); two(); print(first.len, second.len); }
fn main() { both(); }
