enum Link { End, More { next: Link&? } }
struct Cell { value: i64& }
fn main() {
    var end:Link=Link.End;
    let last:Link=Link.More { &end };
    var n=7;
    let cell=Cell { &n };
    let other=Cell { n };
    let kept = &n;
    print(cell.value, other.value, kept);
}
