fn select_ref(left: i64&, right: i64&, take_right: bool) -> i64& {
    if take_right { right } else { left }
}
fn forward_ref(left: i64&, right: i64&, take_right: bool) -> i64& {
    return select_ref(left, right, take_right);
}
fn main() {
    var left: i64 = 41;
    var right: i64 = 17;
    let selected: i64& = forward_ref(left, right, false);
    selected += 1;
    print(left, " ", right);
}
