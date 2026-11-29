struct Holder { value: i64& }
fn write_ref(slot: Holder&, incoming: i64&) {
    slot.value .= incoming;
}
fn forward_store(slot: Holder&, incoming: i64&) {
    write_ref(slot, incoming);
}
fn main() {
    var original: i64 = 1;
    var incoming: i64 = 42;
    var slot = Holder { value: original };
    forward_store(slot, incoming);
    print(slot.value);
}
