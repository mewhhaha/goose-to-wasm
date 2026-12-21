// Each line shows why a transformation in interactions.py needs its guard.
var counter=0;
fn tick()->i64 { counter++; return counter; }
fn run() {
    // Renaming to an occupied name captures an unrelated binding.
    let x=2; let y=3;
    print(x+y, " ", y+y);

    // Independent-looking initializers can share a side effect.
    let a=tick(); let b=tick();
    counter=0;
    let d=tick(); let c=tick();
    print(a-b, " ", c-d);

    // Extracting one expression can remove an evaluation.
    counter=0;
    let twice=tick()+tick();
    counter=0;
    let once=tick();
    print(twice, " ", once+once);

    // A closure reads a captured variable after it has changed.
    var n=5;
    let saved=n;
    fn read()->i64 { n }
    n=7;
    print(saved, " ", read());

    // Moving construction across a mutation changes which length is read.
    var xs:i64[>..]=[1];
    let earlier=make(xs.len);
    xs.push(2);
    var ys=copy(xs);
    xs.append(earlier);
    ys.append(make(ys.len));
    print(xs[2], " ", ys[2]);

    // Serialized bytes are independent of later mutations to the owner.
    let bytes=xs.to_bytes();
    xs[0]=42;
    let back,ok=from_bytes<i64[>..]>(bytes);
    assert(ok);
    print(xs[0], " ", back[0]);
}
fn make(n:i64)->i64[>..] { [n] }
fn main() { run(); }
