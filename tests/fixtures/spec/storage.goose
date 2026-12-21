struct Node { v:i32, next: Node&<u32>? }
struct Item { value: varint }
var calls = 0;
fn item() -> Item { calls++; return Item { calls }; }
fn main() {
    var pool: Node[>..] = [];
    let a: Node& = pool.push(Node { v: 11 });
    pool.push(Node { v: 22, next: a });
    var img = pool.to_bytes();
    let good, ok = from_bytes<Node[>..]>(img);
    let at = img.len - 4;
    // Shift the target by one byte into the first field.
    img[at] += 1;
    let bad, valid = from_bytes<Node[>..]>(img);
    // The verified copy must no longer borrow the input.
    img[1] = 77;
    let link .= good[1].next;
    assert(link);
    print(ok, " ", link.v, " ", valid, " ", bad.len);
    reusable[] var runs: i64[>..] = [];
    var old = runs.alloc_slice(2);
    old[1] = 9;
    runs.free_slice(old);
    var fresh = runs.alloc_slice(2);
    print(old);
    fresh[0] = 7;
    print(old);
    var items: Item[>..] = [];
    for i in 128 { items.push(item()); }
    let bytes = items.to_bytes();
    print(calls, " ", bytes.len, " ", bytes[0], " ", bytes[1]);
}
