enum Tag { a, b, c, d }
enum Mix { x, y { v: i64 } }
struct Node { tag: Tag, n: i64 }
var calls = 0;
fn pick(n: i64) -> Tag {
    calls++;
    if n % 4 == 0 { return Tag.a; }
    if n % 4 == 1 { return Tag.b; }
    if n % 4 == 2 { return Tag.c; }
    return Tag.d;
}
fn replace(tag: Tag&) -> Tag { tag = Tag.d; return Tag.a; }
fn has(list: const Tag[:], tag: Tag) -> bool { for item in list { if item == tag { return true; } } return false; }
fn early(n: i64) -> i64 { if Tag.a == (if n > 0 { return 7 } else { Tag.a }) { return 1; } return 2; }
fn main() {
    var nodes: Node[>..] = [];
    for i in 0..9 { nodes.push(Node { tag: pick(i), n: i }); }
    var count = 0; var other = 0;
    for n in nodes {
        if n.tag == Tag.c { count++; }
        if n.tag != Tag.a && n.tag != pick(n.n + 1) { other++; }
    }
    print(count, " ", other, " ", calls);
    // The left operand is read before the right one changes it.
    var tag = Tag.a;
    print(tag == replace(tag), " ", tag == Tag.d);
    print(has([Tag.a, Tag.b], Tag.b), " ", has([Tag.a, Tag.b], Tag.c));
    print(early(0), " ", early(1));
    // Payloads still take part.
    let same = Mix.y { v: 3 };
    print(same == Mix.y { v: 3 }, " ", same == Mix.y { v: 4 }, " ", same == Mix.x);
}
