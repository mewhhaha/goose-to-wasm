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
    write_number(out, s.len); out.append(s);
}
// A number without a sign, seven bits at a time.
fn write_number(out: u8[>..]&, n: i64) {
    var x = n as! u64; while x > 127 { out.push((x & 127 | 128) as! u8); x >>= 7; } out.push(x as! u8);
}
// How many bytes it has, or 0 if it does not end well.
fn number_size(s: const u8[:]) -> i64 {
    var at = 0; while at < s.len && at < 10 { let b = s[at]; at++; if b < 128 { return if at > 1 && b == 0 || at == 10 && b > 1 { 0 } else { at }; } } return 0;
}
fn read_number(s: const u8[:]) -> i64 {
    var x = 0; var at = 0; loop { let b = s[at]; x |= ((b & 127) as i64) << at * 7; if b < 128 { return x; } at++; }
}
// Which of the elements starts at `at`, or -1.
fn find_start(starts: const i64[:], at: i64) -> i64 {
    var low = 0; var high = starts.len; while low < high { let middle = low + high >> 1; if starts[middle] < at { low = middle + 1; } else { high = middle; } }
    return if low < starts.len && starts[low] == at { low } else { -1 };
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
// The free runs of an array whose slices are used again, as a tree with nodes of
// 512 bytes, so that a place is found in a few steps however many there are. A
// leaf has up to 31 starts in order, then their 31 counts. Every other node has for
// up to 20 nodes below it the first start, then the largest count, then which node
// that is. Node 0 ends the list of nodes without runs, `chain`. A program can write
// into the tree of std's slice_pool, so each number is looked at before it is used:
// an index or an assertion that fails here means that the tree is broken.
struct Leaf { n: i64, link: i64, data: i64[62] }
struct Tree { root: i64, height: i64, chain: i64 }
struct Runs { tree: Tree, leaves: Leaf[>..] }
// The way from the root to a leaf: which nodes, and which place in each. One leads
// to the run before a place, and the other one to the run behind it.
struct Path { height: i64 = 0, node: i64[24] = [0; 24], at: i64[24] = [0; 24] }
var before: Path = Path {}; var behind: Path = Path {};
fn node_on<N>(nodes: N[>..]&, path: Path&, level: i64, node: i64) {
    assert(node > 0 && node < nodes.len); let n = nodes[node].n; path.node[level] = node;
    if level == path.height { assert(n >= 0 && n <= 31); } else { assert(n > 0 && n <= 20); }
}
fn add_place<N>(node: N&, width: i64, columns: i64, at: i64) {
    let n = node.n; assert(at >= 0 && at <= n && n < width); node.n = n + 1;
    for c in columns { var j = c * width + n; while j > c * width + at { node.data[j] = node.data[j - 1]; j--; } }
}
fn drop_place<N>(node: N&, width: i64, columns: i64, at: i64) {
    let n = node.n - 1; assert(at >= 0 && at <= n && n < width); node.n = n;
    for c in columns { for j in c * width + at..c * width + n { node.data[j] = node.data[j + 1]; } }
}
fn most_in<N>(node: N&, width: i64) -> i64 { var m = 0; for c in node.data[width..width + node.n] { if c > m { m = c; } } return m; }
// The nodes above learn that a count, or the largest one, was `old` and is `now`.
fn tell_above<N>(nodes: N[>..]&, path: Path&, from: i64, old: i64, now: i64) {
    var level = from; var was = old; var is = now;
    while level > 0 {
        let below .= nodes[path.node[level]]; let key = below.data[0]; let up .= nodes[path.node[level - 1]]; let k = path.at[level - 1];
        let m = up.data[20 + k]; let most = if is >= m { is } else if was < m { m } else { most_in(below, if level == path.height { 31 } else { 20 }) };
        if up.data[k] == key && most == m { return; } up.data[k] = key; up.data[20 + k] = most; was = m; is = most; level--;
    }
}
fn new_node<N, T>(nodes: N[>..]&, tree: T&) -> i64 {
    let at = tree.chain; if at != 0 { assert(at > 0); tree.chain = nodes[at].link; return at; }
    nodes.push(default<N>()); return nodes.len - 1;
}
fn drop_node<N, T>(nodes: N[>..]&, tree: T&, at: i64) { nodes[at].link = tree.chain; tree.chain = at; }
// The leaf for a start, and the last run in it that doesn't start behind it, or -1.
fn find_run<N, T>(nodes: N[>..]&, tree: T&, path: Path&, start: i64) -> i64 {
    path.height = tree.height; assert(path.height >= 0 && path.height < 24); var at = tree.root;
    for level in path.height {
        node_on(nodes, path, level, at); let node .= nodes[at]; var k = 1; while k < node.n && node.data[k] <= start { k++; }
        path.at[level] = k - 1; at = node.data[39 + k];
    }
    node_on(nodes, path, path.height, at); let leaf .= nodes[at]; var k = 0; while k < leaf.n && leaf.data[k] <= start { k++; } return k - 1;
}
// A run comes into the leaf at the end of the path. A full node gives half to a new
// one, which then comes into the node above.
fn add_run<N, T>(nodes: N[>..]&, tree: T&, path: Path&, place: i64, start: i64, count: i64) {
    var level = path.height; var k = place; var key = start; var most = count; var child = 0; var width = 31; var columns = 2;
    loop {
        let full = path.node[level]; var into = full; var more = 0; let half = width / 2;
        if nodes[full].n == width {
            more = new_node(nodes, tree); assert(more != full); let from .= nodes[full]; let to .= nodes[more]; to.n = width - half; from.n = half;
            for c in columns { for j in width - half { to.data[c * width + j] = from.data[c * width + half + j]; } } if k > half { into = more; k -= half; }
        }
        let node .= nodes[into]; add_place(node, width, columns, k); node.data[k] = key; node.data[width + k] = most; if columns == 3 { node.data[40 + k] = child; }
        if more == 0 { tell_above(nodes, path, level, 0, most); return; }
        if level == 0 {
            let top = new_node(nodes, tree); let root .= nodes[top]; root.n = 2; var i = 0;
            for below in [full, more] { let node .= nodes[below]; root.data[i] = node.data[0]; root.data[20 + i] = most_in(node, width); root.data[40 + i] = below; i++; }
            tree.root = top; tree.height += 1; return;
        }
        tell_above(nodes, path, level, 0x7fffffffffffffff, 0); child = more; key = nodes[more].data[0]; most = most_in(nodes[more], width);
        level--; k = path.at[level] + 1; width = 20; columns = 3;
    }
}
fn drop_run<N, T>(nodes: N[>..]&, tree: T&, path: Path&, k: i64) {
    var level = path.height; var at = path.node[level]; let count = nodes[at].data[31 + k]; drop_place(nodes[at], 31, 2, k);
    if nodes[at].n > 0 || level == 0 { tell_above(nodes, path, level, count, 0); return; }
    loop {
        drop_node(nodes, tree, at); level--; assert(level >= 0); at = path.node[level]; let e = path.at[level]; let most = nodes[at].data[20 + e];
        drop_place(nodes[at], 20, 3, e); if nodes[at].n > 0 { tell_above(nodes, path, level, most, 0); break; }
    }
    while tree.height > 0 {
        let root: i64 = tree.root; assert(root > 0); if nodes[root].n != 1 { break; }
        tree.root = nodes[root].data[40]; tree.height -= 1; drop_node(nodes, tree, root);
    }
}
// Takes the first elements of a run, or all of it.
fn take_run<N, T>(nodes: N[>..]&, tree: T&, path: Path&, k: i64, count: i64) {
    let leaf .= nodes[path.node[path.height]]; let had = leaf.data[31 + k]; if had <= count { drop_run(nodes, tree, path, k); return; }
    leaf.data[k] += count; leaf.data[31 + k] = had - count; tell_above(nodes, path, path.height, had, had - count);
}
// Down to the first run of at least `count` elements, or with 0 to the last run.
// Returns its place in the leaf, or -1.
fn reach_run<N, T>(nodes: N[>..]&, tree: T&, path: Path&, count: i64) -> i64 {
    path.height = tree.height; assert(path.height >= 0 && path.height < 24); var at: i64 = tree.root; var level = 0;
    loop {
        node_on(nodes, path, level, at); let node .= nodes[at]; var k = node.n - 1; let width = if level == path.height { 31 } else { 20 };
        if count > 0 { k = 0; while k < node.n && node.data[width + k] < count { k++; } if k == node.n { return -1; } }
        if level == path.height { return k; } path.at[level] = k; at = node.data[40 + k]; level++;
    }
}
// The first place with room for `count` elements, or else the end, together with
// a run that ends there.
fn place_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, count: i64) -> i64 {
    if count <= 0 || nodes.len == 0 { return length; } var k = reach_run(nodes, tree, before, count);
    if k < 0 { k = reach_run(nodes, tree, before, 0); if k < 0 { return length; } let last .= nodes[before.node[before.height]]; if last.data[k] + last.data[31 + k] != length { return length; } }
    let start = nodes[before.node[before.height]].data[k]; take_run(nodes, tree, before, k, count); return start;
}
// The place in its leaf of the run that starts at `end`, behind run k of the other path, or -1.
fn find_behind<N>(nodes: N[>..]&, k: i64, end: i64) -> i64 {
    let leaf .= nodes[before.node[before.height]]; if k + 1 < leaf.n { if leaf.data[k + 1] != end { return -1; } behind = before; return k + 1; }
    var level = before.height - 1; while level >= 0 && before.at[level] + 1 >= nodes[before.node[level]].n { level--; }
    if level < 0 || nodes[before.node[level]].data[before.at[level] + 1] != end { return -1; }
    behind = before; behind.at[level] += 1;
    while level < behind.height { node_on(nodes, behind, level + 1, nodes[behind.node[level]].data[40 + behind.at[level]]); level++; behind.at[level] = 0; }
    return 0;
}
fn join_run<N, T>(nodes: N[>..]&, tree: T&, k: i64, next: i64, start: i64, count: i64) {
    let own = before.node[before.height]; let leaf .= nodes[own]; let other = behind.node[before.height];
    if k >= 0 && leaf.data[k] + leaf.data[31 + k] == start {
        let had = leaf.data[31 + k]; var now = had + count; if next >= 0 { now += nodes[other].data[31 + next]; } leaf.data[31 + k] = now;
        if next >= 0 && other == own { drop_place(leaf, 31, 2, next); } tell_above(nodes, before, before.height, had, now);
        if next >= 0 && other != own { drop_run(nodes, tree, behind, next); } return;
    }
    if next < 0 { add_run(nodes, tree, before, k + 1, start, count); return; }
    let run .= nodes[other]; let had = run.data[31 + next]; run.data[next] = start; run.data[31 + next] = had + count; tell_above(nodes, behind, behind.height, had, had + count);
}
fn free_run<N, T>(nodes: N[>..]&, tree: T&, start: i64, count: i64) {
    if count <= 0 { return; } if nodes.len == 0 { nodes.push(default<N>()); tree.chain = 0; tree.height = 0; let first = new_node(nodes, tree); tree.root = first; }
    let k = find_run(nodes, tree, before, start); let next = find_behind(nodes, k, start + count); join_run(nodes, tree, k, next, start, count);
}
// The system gets the pages back that only hold free runs, which then are zeros.
// A node that is seen twice means that the tree is broken.
extern fn clear_pages(s: u8[:]) = "gs_clear_pages";
fn trim_runs<N, T>(nodes: N[>..]&, tree: T&, bytes: u8[:], size: i64) -> bool {
    if nodes.len == 0 || bytes.len == 0 || size <= 0 { return true; } let most = bytes.len / size; var seen = 0; var level = 0;
    before.height = tree.height; assert(before.height >= 0 && before.height < 24); node_on(nodes, before, 0, tree.root); before.at[0] = 0;
    while level >= 0 {
        let node .= nodes[before.node[level]]; let k = before.at[level]; if k == 0 { seen++; assert(seen < nodes.len); }
        if level < before.height {
            if k >= node.n { level--; continue; } before.at[level] = k + 1; node_on(nodes, before, level + 1, node.data[40 + k]); level++; before.at[level] = 0; continue;
        }
        for i in node.n { let start = node.data[i]; let count = node.data[31 + i]; assert(start >= 0 && count > 0 && start <= most && count <= most - start); clear_pages(bytes[start * size..(start + count) * size]); }
        level--;
    }
    return true;
}
// Room for more elements behind a run, or a new place for all of it.
fn grow_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, start: i64, old: i64, count: i64) -> i64 {
    if nodes.len == 0 { free_run(nodes, tree, start, old); return place_run(nodes, tree, length, count); }
    let end = start + old; let k = find_run(nodes, tree, before, start); let next = find_behind(nodes, k, end);
    if next >= 0 { let room = nodes[behind.node[behind.height]].data[31 + next]; if room >= count - old || end + room == length { take_run(nodes, tree, behind, next, count - old); return start; } }
    join_run(nodes, tree, k, next, start, old); return place_run(nodes, tree, length, count);
}
fn resize_run<N, T>(nodes: N[>..]&, tree: T&, length: i64, start: i64, old: i64, count: i64) -> i64 {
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
