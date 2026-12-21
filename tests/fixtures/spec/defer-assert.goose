fn main() {
    defer { print("deferred"); }
    print("begin");
    assert(false);
}
