fn main() {
    defer { print("deferred"); }
    print("begin");
    exit(7);
}
