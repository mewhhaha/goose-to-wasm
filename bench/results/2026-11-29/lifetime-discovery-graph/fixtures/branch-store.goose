struct Holder { value: i64& }
fn choose(a: Holder&, b: Holder&, first: bool) -> Holder& {
    if first { a } else { b }
}
fn copy_into(holder: Holder&, value: i64&) {
    holder.value .= value;
}
fn reference(holder: Holder&) -> i64& {
    return holder.value;
}
fn main() {
    var initial_a: i64 = 1;
    var initial_b: i64 = 2;
    var replacement: i64 = 40;
    var a = Holder { value: initial_a };
    var b = Holder { value: initial_b };
    let picked: Holder& = choose(a, b, true);
    copy_into(picked, replacement);
    let out: i64& = reference(picked);
    out += 2;
    print(replacement, " ", a.value - 1);
}
