// What compiled programs need besides their own text.
namespace rt;

fn same_items<T>(a: const T[:], b: const T[:]) -> bool {
    if a.len != b.len { return false; }
    for i in 0..a.len { if a[i] != b[i] { return false; } }
    return true;
}
fn same_links<T>(a: const T[:], b: const T[:]) -> bool {
    if a.len != b.len { return false; }
    for i in 0..a.len { if a[i] .!= b[i] { return false; } }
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
fn quoted(out: u8[>..]&, s: const u8[:]) {
    out.push('"');
    for c in s {
        if c == '"' || c == '\\' { out.push('\\'); out.push(c); } else if c == '\n' { out.append("\\n"); } else if c == '\t' { out.append("\\t"); } else if c == '\r' { out.append("\\r"); } else { out.push(c); }
    }
    out.push('"');
}
// The low bits of a number with these bits, which is 2^63 or more.
fn wrapped(bits: i64) -> i64 {
    let shift = (bits >> 52 & 2047) - 1075; if shift < 0 || shift > 63 { return 0; }
    let r = (bits & 0xfffffffffffff | 0x10000000000000) << shift; return if bits < 0 { -r } else { r };
}
fn write_image(out: u8[>..]&, s: const u8[:]) {
    var size = s.len; while size > 127 { out.push((size & 127 | 128) as! u8); size >>= 7; } out.push(size as! u8); out.append(s);
}
// Where the elements start in the image of an array: behind their size in
// bytes, seven bits at a time. -1 if the size is not that of the rest.
recursive fn image_start(s: const u8[:]) -> i64 {
    var size = 0; var at = 0;
    while at < s.len && at < 9 {
        size |= ((s[at] & 127) as i64) << at * 7; at++;
        if s[at - 1] < 128 { return if s.len - at == size && (at == 1 || s[at - 1] != 0) { at } else { -1 }; }
    }
    return -1;
}
// Whether a byte of each element is at most that: a bool or a tag.
recursive fn bytes_fit(s: const u8[:], start: i64, size: i64, at: i64, most: i64) -> bool {
    var i = start + at; while i < s.len { if s[i] as i64 > most { return false; } i += size; } return true;
}
// The free runs of an array whose slices are used again: leaves of up to 31
// runs in the order of their places, linked. A leaf has 31 starts, then 31
// counts. Leaf 0 ends the list; `chain` has the leaves without runs.
struct Leaf { n: i64, link: i64, data: i64[62] }
struct Tree { root: i64, height: i64, chain: i64 }
struct Runs { tree: Tree, leaves: Leaf[>..] }
fn drop_run<N, T>(nodes: N[>..]&, tree: T&, before: i64, at: i64, i: i64) {
    let l .= nodes[at]; l.n -= 1;
    for k in i..l.n { l.data[k] = l.data[k + 1]; l.data[31 + k] = l.data[32 + k]; }
    if l.n == 0 { if before == 0 { tree.root = l.link; } else { nodes[before].link = l.link; } l.link = tree.chain; tree.chain = at; }
}
// The first place with room for `count` elements, or else the end.
recursive fn place_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, count: i64) -> i64 {
    if count == 0 || nodes.len == 0 { return length; }
    var at = tree.root; var before = 0; var last = 0; var last_before = 0;
    while at != 0 {
        let l .= nodes[at];
        for i in l.n {
            if l.data[31 + i] >= count {
                let found = l.data[i]; l.data[i] = found + count; l.data[31 + i] -= count;
                if l.data[31 + i] == 0 { drop_run(nodes, tree, before, at, i); } return found;
            }
        }
        last = at; last_before = before; before = at; at = l.link;
    }
    if last == 0 { return length; } let i = nodes[last].n - 1; if i < 0 { return length; }
    let found = nodes[last].data[i]; if found + nodes[last].data[31 + i] != length { return length; }
    drop_run(nodes, tree, last_before, last, i); return found;
}
fn new_leaf<N, T>(nodes: N[>..]&, tree: T&) -> i64 {
    let at = tree.chain; if at != 0 { tree.chain = nodes[at].link; nodes[at].link = 0; nodes[at].n = 0; return at; }
    if nodes.len == 0 { nodes.push(default<N>()); } nodes.push(default<N>()); return nodes.len - 1;
}
recursive fn free_run<N, T>(nodes: N[>..]&, tree: T&, start: i64, count: i64) {
    if count == 0 { return; } if nodes.len == 0 || tree.root == 0 { let first = new_leaf(nodes, tree); tree.root = first; }
    var at = tree.root; var before = 0;
    loop { let next = nodes[at].link; if next == 0 || nodes[next].data[0] > start { break; } before = at; at = next; }
    let l .= nodes[at]; var i = 0; while i < l.n && l.data[i] < start { i++; }
    // What follows can be in the next leaf.
    let end = start + count; var next = at; var next_before = before; var k = i; if i == l.n { next = l.link; next_before = at; k = 0; }
    let touches = next != 0 && k < nodes[next].n && nodes[next].data[k] == end;
    if i > 0 && l.data[i - 1] + l.data[30 + i] == start {
        l.data[30 + i] += count; if touches { l.data[30 + i] += nodes[next].data[31 + k]; drop_run(nodes, tree, next_before, next, k); } return;
    }
    if touches { nodes[next].data[k] = start; nodes[next].data[31 + k] += count; return; }
    if l.n == 31 {
        let more = new_leaf(nodes, tree); let from .= nodes[at]; let to .= nodes[more]; to.link = from.link; from.link = more; to.n = 15; from.n = 16;
        for j in 15 { to.data[j] = from.data[16 + j]; to.data[31 + j] = from.data[47 + j]; }
        if i > 16 { at = more; i -= 16; }
    }
    let into .= nodes[at]; var j = into.n; while j > i { into.data[j] = into.data[j - 1]; into.data[31 + j] = into.data[30 + j]; j--; }
    into.data[i] = start; into.data[31 + i] = count; into.n += 1;
}
// Room for more elements behind a run, or a new place for all of it.
recursive fn grow_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, start: i64, old: i64, count: i64) -> i64 {
    let end = start + old; var at = if nodes.len == 0 { 0 } else { tree.root }; var before = 0;
    while at != 0 {
        let l .= nodes[at];
        for i in l.n { if l.data[i] == end {
            let more = l.data[31 + i];
            if old + more > count { l.data[i] += count - old; l.data[31 + i] -= count - old; return start; }
            if old + more == count || end + more == length { drop_run(nodes, tree, before, at, i); return start; }
        } }
        before = at; at = l.link;
    }
    free_run(nodes, tree, start, old); return place_run(nodes, tree, length, count);
}
recursive fn resize_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, start: i64, old: i64, count: i64) -> i64 {
    if count <= old { free_run(nodes, tree, start + count, old - count); return start; }
    if old == 0 { return place_run(nodes, tree, length, count); } if start + old == length { return start; }
    return grow_run(nodes, tree, length, start, old, count);
}
fn next_slot(free: i64[>..]&, length: i64) -> i64 { if free.len > 0 { return free.pop(); } return length; }

extern fn number_of(bits: u64) -> f64 = "gs_f64_from_bits";
extern fn bits_of(x: f64) -> u64 = "gs_f64_to_bits";
// The rest of a division, exactly: x - n * y with n rounded toward zero.
fn float_rest(a: f64, b: f64) -> f64 {
    let low = 0xfffffffffffff as u64; let one = 0x10000000000000 as u64;
    let x = bits_of(a); let size = bits_of(b) & 0x7fffffffffffffff; let sign = x & 0x8000000000000000;
    var e = (x >> 52 & 2047) as i64; var f = (size >> 52) as i64; if size == 0 || e == 2047 || b != b { return (a * b) / (a * b); }
    var rest = x & low; var by = size & low;
    if e == 0 { e = 1; while rest < one && rest != 0 { rest <<= 1; e--; } } else { rest |= one; }
    if f == 0 { f = 1; while by < one { by <<= 1; f--; } } else { by |= one; }
    if e < f { return a; }
    while e > f { if rest >= by { rest -= by; } rest <<= 1; e--; }
    if rest >= by { rest -= by; } if rest == 0 { return number_of(sign); }
    while rest < one { rest <<= 1; f--; }
    if f > 0 { rest = rest & low | (f as u64) << 52; } else { rest >>= 1 - f; }
    return number_of(sign | rest);
}
