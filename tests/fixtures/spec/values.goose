let offset = 19;
struct Pair<T,> { first: T, second: i64 = offset, }
enum Choice { One, Two, }
fn main() {
    // The local must not shadow the default's global.
    let offset = 5;
    let checkfree = 9;
    let p = Pair<i64> { offset, };
    let xs = [p.first, p.second,];
    print(change(xs[0],), " ", xs[0], " ", xs[1], " ", checkfree);
    print(select(Choice.Two,), " ", later(4));
    let byte: u8 = 'x';
    var bytes: u8[>..] = [];
    bytes.push('x');
    print(str('x'), " ", byte, " ", bytes, " ", true, " ", false);
    var a = []; a.push(3);
    var b = []; b.append([4, 5]);
    var c = []; format(c, 6);
    var d = []; d = [7, 8];
    print(a, b, c, d);
}
fn change(var n: i64,) -> i64 { n += 3; return n; }
fn select(c: Choice) -> i64 { return match c { One => 1, Two => 2, }; }
fn later(n: i64) -> i64 { return twice(n); }
fn twice(n: i64) -> i64 { return n * 2; }
// A generic body is checked only when used.
fn unused<T>(x: T) { print(x.no_such_field); }
extern fn missing_definition();
