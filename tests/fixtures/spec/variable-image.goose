struct Item { value: varint }
var calls = 0;
fn item() -> Item { calls++; return Item { calls }; }
fn main() {
    var items: Item[>..] = [];
    for i in 128 { items.push(item()); }
    let bytes = items.to_bytes();
    print(calls, " ", bytes.len, " ", bytes[0], " ", bytes[1]);
}
