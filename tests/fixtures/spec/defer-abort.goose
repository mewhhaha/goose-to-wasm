fn main() {
    defer { print("deferred"); }
    print("begin");
    abort("stopped");
}
