// A later result both reads and changes the local. It must not write
// through the replacement result, even if both strings have the same size.
fn change(s: u8[>..]&) -> u8 {
    let before = s[0];
    s[0] = 'Z';
    return before;
}
recursive fn choose(keep: bool) -> u8[>..], u8 {
    var s = str("ab");
    if keep { return s, 0; }
    return str("xy"), change(s);
}
fn main() {
    let a, old = choose(false);
    let b, zero = choose(true);
    print(a, " ", old, " ", b, " ", zero);
}
