import std;

fn main() {
    var total: i64 = 0;
    for iter in 0..5000 {
        var tmp: i64[>..] = [];
        for j in 0..2048 {
            tmp.push(iter + j);
        }
        total += tmp[0] + tmp[2047];
    }
    print("total=", total);
}
