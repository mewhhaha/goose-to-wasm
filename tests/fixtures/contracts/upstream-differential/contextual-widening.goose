struct Pair { x:u16, y:i64 }
fn ratio(p:Pair) -> f64 { (p.y*2+p.y) as f64 + 0.25 }
fn widen(p:Pair, xs:const u8[:]) -> i64 {
    var total:i64=0;
    total += xs[0] as i64;
    return total + p.x as i64;
}
fn width(xs:const u8[:]) -> i64 { -1 - (xs[0] as i64) }
fn main() {
    let p=Pair{3,5};
    let xs:u8[2]=[4,5];
    print(widen(p,xs), " ", ratio(p), " ", width(xs));
}
