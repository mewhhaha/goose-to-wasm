import std;

fn main() {
    // 4 live growable arrays grown in lockstep to 250k i64 elements each (2 MiB each = 8 MiB live).
    // Adversarial fragmentation test for non-coalescing power-of-2 segregated free lists inside 16 MiB.
    var a: i64[>..] = [];
    var b: i64[>..] = [];
    var c: i64[>..] = [];
    var d: i64[>..] = [];

    for i in 0..250000 {
        a.push(i * 3 + 1);
        b.push(i * 5 + 2);
        c.push(i * 7 + 3);
        d.push(i * 11 + 4);
    }

    var sum: i64 = 0;
    for i in 0..250000 {
        sum += a[i] ^ b[i] ^ c[i] ^ d[i];
    }
    print("sum=", sum);
}
