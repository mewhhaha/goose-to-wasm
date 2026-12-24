// Run by tests/test_portable_host.py with each host. The test holds the other
// end of every socket. Everything printed is the same on Linux and macOS.
import std;
import os;
import linux;

fn port(address: const u8[:]) -> i64 { return address[2] as i64 << 8 | address[3]; }

fn unix(path: const u8[:]) {
    var home: u8[>..] = [];
    print(linux::getenv("GOOSE_HOST_TEST", home), " ", home, " ", linux::getenv("GOOSE_HOST", home));
    print(linux::connect_unix("/absent/socket"), " ", linux::connect_unix(""));
    let sock = linux::connect_unix(path) as! i32;
    var bytes: u8[16] = [0; 16];
    var fds: i32[4] = [-1; 4];
    let n, count = linux::receive(sock, bytes[..], fds[..]);
    print(bytes[..n], " ", count);
    let sent = fds;

    // Offset 100 does not start a page.
    var m = linux::Shared {};
    print(linux::map(fds[0], 100, 8000, true, m), " ", linux::size(fds[0]));
    linux::copy_in(m, 0, bytes[..4]);
    print(bytes[..4]);
    linux::copy_out(m, 7996, "last");
    for _ in 50000 { let _ = linux::add32(m, 4, 1); }
    linux::store32(m, 8, 0xfffffff0);
    print(linux::load32(m, 8), " ", linux::swap32(m, 8, 7), " ", linux::compare_swap32(m, 8, 6, 1), " ",
        linux::compare_swap32(m, 8, 7, 9), " ", linux::load32(m, 8));
    linux::store64(m, 12, -5);
    print(linux::load64(m, 12));
    var past = linux::Shared {};
    print(linux::map(fds[0], 8190, 8, false, past), " ", linux::map(-1, 0, 8, false, past));

    print(linux::wait([sock, fds[1]], linux::READABLE, 20), " ", linux::wait([-1, sock], linux::WRITABLE, -1));
    let mine = linux::memfd(4096) as! i32;
    var own = linux::Shared {};
    let _ = linux::map(mine, 0, 4096, true, own);
    linux::copy_out(own, 0, "from goose");
    print(linux::send(sock, "done", [mine]));
    // Two descriptors for a list with room for one: both are closed.
    let lost, kept = linux::receive(sock, bytes[..], fds[..1]);
    print(lost, " ", kept);
    // The other end is closed by now. Writing gives an error and no signal.
    print(linux::receive(sock, bytes[..], fds[..]));
    print(linux::send(sock, "x"));
    // Neither does writing to a socket from the peer, whether its other end
    // was closed before it arrived or after.
    print(linux::send(sent[2], "x"), " ", linux::send(sent[3], "x"));

    var pair: i32[2] = [-1; 2];
    print(linux::socket_pair(pair), " ", linux::set_nonblocking(pair[0]), " ", linux::read(pair[0], bytes[..]));
    print(linux::write(pair[1], "both"), " ", linux::wait(pair[..], linux::READABLE, -1), " ", linux::read(pair[0], bytes[..]));
    print(linux::unmap(m), " ", linux::close(mine), " ", linux::close(mine));
    print(linux::getpid() > 0, " ", linux::getuid() >= 0);
}

fn network() {
    let loopback: u8[16] = [2, 0, 0, 0, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0];
    var data: u8[64] = [0; 64];
    var from: u8[28] = [0; 28];

    // Some machines have no IPv6.
    let six = linux::socket(linux::INET6, linux::DATAGRAM) as! i32;
    var local: u8[28] = [0; 28];
    local[0] = 10;
    local[23] = 1;
    if six < 0 || linux::set_option(six, 41, 26, 1) != 0 || linux::bind(six, local[..]) != 0 { print("28 10 0"); }
    else { print(linux::local_address(six, from[..]), " ", from[0], " ", from[1]); }

    let udp = linux::socket(linux::INET, linux::DATAGRAM) as! i32;
    print(linux::set_option(udp, 1, 7, 65536), " ", linux::set_option(udp, 0, 1, 0xb8), " ", linux::set_option(udp, 0, 10, 2),
        " ", linux::bind(udp, loopback[..]), " ", linux::bind(udp, loopback[..]));
    let web = linux::socket(linux::INET, linux::STREAM) as! i32;
    print(linux::set_option(web, 1, 2, 1), " ", linux::set_option(web, 6, 1, 1), " ", linux::set_option(web, 41, 999, 1),
        " ", linux::bind(web, loopback[..]), " ", linux::listen(web, 4));
    let none, no_address = linux::receive_from(udp, data[..], from[..], linux::DONTWAIT);
    print(none, " ", no_address, " ", linux::accept(web));
    let start = clock_ns();
    print(linux::wait_us([udp, web], linux::READABLE, 1500), " ", clock_ns() - start >= 1500000);
    var name: u8[28] = [0; 28];
    let size = linux::local_address(udp, name[..]);
    print(size, " ", port(name[..]));
    let short = linux::local_address(web, name[..4]);
    print(short, " ", port(name[..]));

    // The peer sends "ping", 100 bytes and an empty datagram, in that order.
    print(linux::wait_us([web, udp], linux::READABLE, -1));
    let n, room = linux::receive_from(udp, data[..], from[..]);
    print(data[..n], " ", room, " ", from[0], " ", from[1], " ", from[4]);
    print(linux::send_to(udp, from[..room], "pong"));
    let _ = linux::wait([udp], linux::READABLE, -1);
    let cut, partial = linux::receive_from(udp, data[..], from[..4]);
    print(cut, " ", partial);
    let _ = linux::wait([udp], linux::READABLE, -1);
    let empty, _ = linux::receive_from(udp, data[..], from[..]);
    print(empty);

    let _ = linux::wait([web], linux::READABLE, -1);
    let peer = linux::accept(web) as! i32;
    var fds: i32[1] = [-1];
    let early, _ = linux::receive(peer, data[..], fds[..]);
    print(early);
    print(linux::send(peer, "hello"));
    let _ = linux::wait([peer], linux::READABLE, -1);
    let got, _ = linux::receive(peer, data[..], fds[..]);
    print(data[..got]);
    print(linux::close(peer), " ", linux::bind(-1, loopback[..]), " ", linux::listen(0, 1));
}

fn main() {
    var path: u8[>..] = [];
    arg(1, path);
    unix(path);
    network();
    // A mapping rejects an offset past its end.
    let fd = linux::memfd(64) as! i32;
    var small = linux::Shared {};
    print(linux::map(fd, 0, 64, true, small));
    var bytes: u8[16] = [0; 16];
    linux::copy_in(small, 50, bytes[..]);
    print("not reached");
}
