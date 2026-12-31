// What compiled programs need besides their own text.
namespace rt;

fn same_items<T>(a: const T[:], b: const T[:]) -> bool {
    if a.len != b.len { return false; }
    for i in 0..a.len { if a[i] != b[i] { return false; } }
    return true;
}
fn integer(out: u8[>..]&, v: i64) {
    if v < 0 { out.push('-'); unsigned(out, (0 - v) as! u64); } else { unsigned(out, v as! u64); }
}
fn unsigned(out: u8[>..]&, v: u64) {
    var digits: u8[24] = [0; 24]; var at = 24; var rest = v;
    loop { at--; digits[at] = '0' + (rest % 10) as! u8; rest = rest / 10; if rest == 0 { break; } }
    out.append(digits[at..]);
}
fn integer(out: u8[..64]&, v: i64) { var s: u8[>..] = []; integer(s, v); out.append(s); }
fn quoted(out: u8[>..]&, s: const u8[:]) {
    out.push('"');
    for c in s {
        if c == '"' || c == '\\' { out.push('\\'); out.push(c); } else if c == '\n' { out.append("\\n"); } else if c == '\t' { out.append("\\t"); } else { out.push(c); }
    }
    out.push('"');
}
// Where the elements start in the image of an array: behind their size in
// bytes, seven bits at a time. -1 if the size is not that of the rest.
recursive fn image_start(s: const u8[:]) -> i64 {
    var size = 0; var at = 0;
    while at < s.len && at < 9 {
        size |= ((s[at] & 127) as i64) << at * 7; at++;
        if s[at - 1] < 128 { return if s.len - at == size { at } else { -1 }; }
    }
    return -1;
}
