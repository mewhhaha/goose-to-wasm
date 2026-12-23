// Run by tests/test_linux_host.py, which is the other side of each socket.
import std;
import os;
import linux;

fn port(address: const u8[:]) -> i64 { return address[2] as i64 << 8 | address[3]; }

fn main() {
    let loopback: u8[16] = [2, 0, 0, 0, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0];
    var data: u8[64] = [0; 64];
    var from: u8[28] = [0; 28];

    // The machine's addresses: a header with the length, RTM_GETADDR and
    // REQUEST | DUMP, then an ifaddrmsg. The answer starts with RTM_NEWADDR.
    let list = linux::socket(linux::NETLINK, linux::RAW) as! i32;
    let ask: u8[24] = [24, 0, 0, 0, 22, 0, 1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    let kernel: u8[12] = [16, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    print(linux::send_to(list, kernel[..], ask[..]), " ", linux::wait([list], linux::READABLE, 5000));
    let _, sender = linux::receive_from(list, data[..], from[..]);
    print(sender, " ", data[4]);
    let six = linux::socket(linux::INET6, linux::DATAGRAM) as! i32;
    print(six < 0 || linux::set_option(six, 41, 26, 0) == 0);  // some machines have no IPv6

    let udp = linux::socket(linux::INET, linux::DATAGRAM) as! i32;
    print(linux::set_option(udp, 1, 7, 65536), " ", linux::bind(udp, loopback[..]), " ", linux::bind(udp, loopback[..]));
    let web = linux::socket(linux::INET, linux::STREAM) as! i32;
    print(linux::set_option(web, 1, 2, 1), " ", linux::set_option(web, 41, 999, 1), " ", linux::bind(web, loopback[..]),
        " ", linux::listen(web, 4));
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
    print(data[..n], " ", room, " ", from[0], " ", from[4]);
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
    print(linux::close(peer), " ", linux::send_to(udp, from[..0], "x"), " ", linux::bind(-1, loopback[..]));
}
