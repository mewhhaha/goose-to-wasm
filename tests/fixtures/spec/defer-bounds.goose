fn main() {
    defer { print("deferred"); }
    print("begin");
    let xs = [1]; var i = 1; print(xs[i]);
}
