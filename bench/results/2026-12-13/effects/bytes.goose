root struct Buffer { tag: i64 = 19, data: u8[>..] = [] }

fn main() {
    var b = Buffer {};
    for i in 750000 {
        let v = i as! u8;
        b.data.push(v);
        b.data.append([v, v, v]);
    }
    var sum: i64 = 0;
    for i in 3000000 { sum += b.data[(i + b.tag) % 3000000]; }
    print(sum);
}
