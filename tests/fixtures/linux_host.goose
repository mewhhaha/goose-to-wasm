// Run by tests/test_linux_host.py, which holds the other end of the socket.
import std;
import os;
import linux;

fn main() {
    var name: u8[>..] = [];
    name.push(0);  // an abstract socket
    var given: u8[>..] = [];
    arg(1, given);
    name.append(given);
    var home: u8[>..] = [];
    print(linux::getenv("GOOSE_HOST_TEST", home), " ", home, " ", linux::getenv("GOOSE_HOST", home));
    print(linux::connect_unix("/absent/socket"));
    let sock = linux::connect_unix(name) as! i32;
    var bytes: u8[16] = [0; 16];
    var fds: i32[4] = [-1; 4];
    let n, count = linux::receive(sock, bytes[..], fds[..]);
    print(bytes[..n], " ", count);

    // Offset 100 does not start a page.
    var m = linux::Shared {};
    print(linux::map(fds[0], 100, 8000, true, m), " ", linux::size(fds[0]));
    linux::copy_in(m, 0, bytes[..4]);
    print(bytes[..4]);
    var floats: f32[1] = [0.0];
    linux::copy_in(m, 0, floats[..]);
    print(floats[0] > 1e20);  // "peer" as a number
    linux::copy_out(m, 7996, "last");
    for _ in 50000 { let _ = linux::add32(m, 4, 1); }
    linux::store32(m, 8, 0xfffffff0);
    print(linux::load32(m, 8), " ", linux::swap32(m, 8, 7), " ", linux::compare_swap32(m, 8, 6, 1), " ",
        linux::compare_swap32(m, 8, 7, 9), " ", linux::load32(m, 8));
    linux::store64(m, 12, -5);
    print(linux::load64(m, 12));
    var past = linux::Shared {};
    print(linux::map(fds[0], 8190, 8, false, past), " ", linux::map(-1, 0, 8, false, past));

    print(linux::wait([sock, fds[1]], linux::READABLE, 20));
    let event = linux::eventfd() as! i32;
    let one: u8[8] = [1, 0, 0, 0, 0, 0, 0, 0];
    print(linux::write(event, one[..]), " ", linux::wait([sock, event], linux::READABLE, -1));

    let mine = linux::memfd(4096) as! i32;
    var own = linux::Shared {};
    let _ = linux::map(mine, 0, 4096, true, own);
    linux::copy_out(own, 0, "from goose");
    print(linux::send(sock, "done", [mine]));

    // Two descriptors for a list with room for one: both are closed.
    let lost, kept = linux::receive(sock, bytes[..], fds[..1]);
    print(lost, " ", kept);
    print(linux::unmap(m), " ", linux::close(event), " ", linux::close(event));
    linux::copy_in(own, 4090, bytes[..]);
    print("not reached");
}
