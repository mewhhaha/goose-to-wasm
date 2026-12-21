fn make(i:i64) -> i64[>..] { return [i, i+1, i+2, i+3]; }
fn main() {
    var values:i64[>..] = [];
    for i in 500000 { values.append(make(i)); }
    var sum=0;
    for x in values { sum += x; }
    print(values.len," ",sum);
}
