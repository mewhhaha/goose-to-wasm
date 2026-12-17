fn main() {
    let n: i64 = 64000;
    qlimit<i64>(n);
    for i in 0..n { assert(qput(i)); }
    assert(!qput(7));
    for i in 0..n { assert(qget<i64>() == i); }
    let _, ok = qpoll<i64>();
    assert(!ok);
    print("ok");
}
