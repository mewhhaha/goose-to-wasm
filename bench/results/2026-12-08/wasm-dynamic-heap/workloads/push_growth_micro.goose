import std;

fn main() {
    // 4 live growable arrays grown in lockstep to 125k i64 elements each (1 MiB each = 4 MiB live),
    // plus 500 scoped 32 KiB churn iterations. Fits in default 16 MiB Wasm32 in both modes.
    var a: i64[>..] = [];
    var b: i64[>..] = [];
    var c: i64[>..] = [];
    var d: i64[>..] = [];

    for i in 0..125000 {
        a.push(i * 3 + 1);
        b.push(i * 5 + 2);
        c.push(i * 7 + 3);
        d.push(i * 11 + 4);
    }

    var churn: i64 = 0;
    for iter in 0..500 {
        var scratch: i64[>..] = [];
        for j in 0..4096 {
            scratch.push(iter ^ j);
        }
        churn += scratch[0] + scratch[4095];
    }

    var sum: i64 = churn;
    for i in 0..125000 {
        sum += a[i] ^ b[i] ^ c[i] ^ d[i];
    }
    print("sum=", sum);
}
