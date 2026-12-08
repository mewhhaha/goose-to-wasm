// Adapted from examples/sorting.goose with n = 750,000 (~3.0 MiB per array:
// exceeds fixed 5-region ~2.79 MiB/region ceiling inside default 16 MiB Wasm32,
// while fitting comfortably inside the dynamic heap).
import std;

fn insertion_sort(xs: i32[:]) {
    for i in 1..xs.len {
        let v = xs[i];
        var j = i;
        while j > 0 && xs[j - 1] > v {
            xs[j] = xs[j - 1];
            j--;
        }
        xs[j] = v;
    }
}

recursive fn merge_sort(xs: i32[:], tmp: i32[:]) {
    if xs.len <= 16 { insertion_sort(xs); return; }
    let mid = xs.len / 2;
    merge_sort(xs[..mid], tmp[..mid]);
    merge_sort(xs[mid..], tmp[mid..]);
    var i = 0;
    var j = mid;
    var k = 0;
    while i < mid && j < xs.len {
        if xs[j] < xs[i] { tmp[k] = xs[j]; j++; } else { tmp[k] = xs[i]; i++; }
        k++;
    }
    while i < mid { tmp[k] = xs[i]; i++; k++; }
    while j < xs.len { tmp[k] = xs[j]; j++; k++; }
    copy_from(xs, tmp[..xs.len]);
}

fn is_sorted(xs: i32[:]) -> bool {
    for i in 1..xs.len { if xs[i - 1] > xs[i] { return false; } }
    return true;
}

fn random_ints(n: i64, seed: u64) -> i32[>..] {
    var r = rng { seed };
    var xs: i32[>..] = [];
    for i in n { xs.push(r.rand_int(1000000) as i32); }
    return xs;
}

fn main() {
    var small: i32[>..] = [5, 2, 9, 1, 5, 6, 3];
    insertion_sort(small);
    var part: i32[>..] = [9, 8, 7, 6, 5, 4, 3, 2, 1];
    insertion_sort(part[2..7]);

    let n = 750000;
    var a = random_ints(n, 1);
    var scratch: i32[>..] = [];
    scratch.resize(n, 0);
    merge_sort(a, scratch);

    var b = random_ints(n, 1);
    sort(b);
    var same = a.len == b.len;
    for i in a.len { if a[i] != b[i] { same = false; } }
    print("n=", n, " sorted=", is_sorted(a), " same=", same, " mid=", a[n / 2], " small=", small[0], " part=", part[2]);
}
