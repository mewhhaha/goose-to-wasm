fn main() {
    var a: i64[>..] = [];
    for i in 3000000 { a.push(i); }
    var sum: i64 = 0;
    for n in a { sum += n; }
    print(sum);
}
