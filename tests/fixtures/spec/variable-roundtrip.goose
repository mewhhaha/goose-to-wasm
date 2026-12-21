struct Item { value: varint, live: bool }
fn main() {
    var items: Item[>..] = [];
    items.push(Item { -65, true });
    items.push(Item { 42, false });
    var bytes = items.to_bytes();
    let back, ok = from_bytes<Item[>..]>(bytes);
    bytes[1] = 0;
    var sum = 0;
    for it in back { sum += it.value; }
    print(ok, " ", back.len, " ", sum);
    let cut:  u8[2] = [1, 128];
    let over: u8[4] = [3, 128, 0, 1];
    let flag: u8[3] = [2, 0, 2];
    let bad, a = from_bytes<Item[>..]>(cut);
    let long, b = from_bytes<Item[>..]>(over);
    let invalid, c = from_bytes<Item[>..]>(flag);
    print(a, b, c, " ", bad.len, long.len, invalid.len);
}
