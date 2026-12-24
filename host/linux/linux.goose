// Linux for Goose programs linked with the host in this directory. See
// README.md. Functions return a negative errno value on failure.
namespace linux;

import std;

extern fn linux_read(out: u8[:], fd: i64) -> i64;
extern fn linux_write(data: const u8[:], fd: i64) -> i64;
extern fn linux_close(fd: i64) -> i64;
extern fn linux_getpid() -> i64;
extern fn linux_getuid() -> i64;
extern fn linux_environment() -> i64;
extern fn linux_size(fd: i64) -> i64;
extern fn linux_fcntl(fd: i64, op: i64, arg: i64) -> i64;
extern fn linux_poll_us(records: i32[:], timeout_us: i64) -> i64;
extern fn linux_connect_unix(path: const u8[:], flags: i64) -> i64;
extern fn linux_socketpair(fds: i32[:]) -> i64;
extern fn linux_send(data: const u8[:], fds: const i32[:], fd: i64, flags: i64) -> i64;
extern fn linux_receive(out: u8[:], fds: i32[:], fd: i64, flags: i64) -> i64;
extern fn linux_socket(domain: i64, kind: i64, protocol: i64) -> i64;
extern fn linux_setsockopt(fd: i64, level: i64, name: i64, value: i64) -> i64;
extern fn linux_bind(address: const u8[:], fd: i64) -> i64;
extern fn linux_getsockname(out: u8[:], fd: i64) -> i64;
extern fn linux_listen(fd: i64, backlog: i64) -> i64;
extern fn linux_accept(fd: i64) -> i64;
extern fn linux_sendto(data: const u8[:], to: const u8[:], fd: i64, flags: i64) -> i64;
extern fn linux_recvfrom(out: u8[:], from: u8[:], fd: i64, flags: i64) -> i64;
extern fn linux_eventfd(value: i64, flags: i64) -> i64;
extern fn linux_memfd(size: i64) -> i64;
extern fn linux_map(fd: i64, offset: i64, len: i64, writable: i64) -> i64;
extern fn linux_unmap(at: i64, len: i64) -> i64;
// These trust the address. Use the functions on Shared unless the caller has
// already checked it.
extern fn linux_copy_in(out: u8[:], at: i64) -> i64;
extern fn linux_copy_in32(out: f32[:], at: i64) -> i64;
extern fn linux_copy_out(data: const u8[:], at: i64) -> i64;
extern fn linux_load32(at: i64) -> i64;
extern fn linux_load64(at: i64) -> i64;
extern fn linux_store32(at: i64, value: i64) -> i64;
extern fn linux_store64(at: i64, value: i64) -> i64;
extern fn linux_swap32(at: i64, value: i64) -> i64;
extern fn linux_add32(at: i64, value: i64) -> i64;
extern fn linux_cas32(at: i64, expected: i64, value: i64) -> i64;

const NONBLOCK: i64 = 0x800;      // connect_unix, eventfd
const DONTWAIT: i64 = 0x40;       // send, receive, send_to, receive_from
const READABLE: i64 = 1;          // wait
const WRITABLE: i64 = 4;
const INET: i64 = 2;              // socket domains
const INET6: i64 = 10;
const NETLINK: i64 = 16;
const STREAM: i64 = 1;            // socket kinds
const DATAGRAM: i64 = 2;
const RAW: i64 = 3;
const MAX_DESCRIPTORS: i64 = 28;  // in one message
const PAGE: i64 = 65536;          // the largest page size on arm64

fn read(fd: i32, out: u8[:]) -> i64 { linux_read(out, fd) }
fn write(fd: i32, data: const u8[:]) -> i64 { linux_write(data, fd) }
fn close(fd: i32) -> i64 { linux_close(fd) }
fn getpid() -> i64 { linux_getpid() }
fn getuid() -> i64 { linux_getuid() }
// Appends the value of an environment variable. Unlike os::getenv, this needs
// no --allow-env when the program starts.
fn getenv(name: const u8[:], out: u8[>..]&) -> bool {
    let fd = linux_environment() as! i32;
    if fd < 0 { return false; }
    defer { let _ = close(fd); }
    var all: u8[>..] = [];
    loop {
        var part: u8[4096] = [0; 4096];
        let n = read(fd, part[..]);
        if n <= 0 { break; }
        all.append(part[..n]);
    }
    var start: i64 = 0;
    for b, i in all {
        if b != 0 { continue; }
        let entry = all[start..i];
        if entry.len > name.len && entry[name.len] == '=' && entry[..name.len] == name {
            out.append(entry[name.len + 1..]);
            return true;
        }
        start = i + 1;
    }
    return false;
}
fn size(fd: i32) -> i64 { linux_size(fd) }
fn set_nonblocking(fd: i32) -> i64 {
    let flags = linux_fcntl(fd, 3, 0);
    if flags < 0 { return flags; }
    return linux_fcntl(fd, 4, flags | NONBLOCK);
}

// Connects to a Unix stream socket. A path that starts with a zero byte names
// an abstract socket. New descriptors are always close-on-exec.
fn connect_unix(path: const u8[:], flags: i64 = 0) -> i64 { linux_connect_unix(path, flags) }
fn socket_pair(fds: i32[2]&) -> i64 { linux_socketpair(fds[..]) }

fn send(fd: i32, data: const u8[:], fds: const i32[:] = [], flags: i64 = 0) -> i64 {
    linux_send(data, fds, fd, flags)
}
// Returns the bytes received and the number of descriptors stored in `fds`.
// If the message carried more, all are closed and the result is EMSGSIZE.
fn receive(fd: i32, out: u8[:], fds: i32[:], flags: i64 = 0) -> i64, i64 {
    let got = linux_receive(out, fds, fd, flags);
    if got < 0 { return got, 0; }
    return got & 0xffffffff, got >> 32;
}

// Internet and netlink sockets. Addresses are raw Linux sockaddr structures,
// with ports in network order. These sockets never block: when nothing is
// there, or a send has no room, the result is EAGAIN (-11).
fn socket(domain: i64, kind: i64, protocol: i64 = 0) -> i64 { linux_socket(domain, kind, protocol) }
fn set_option(fd: i32, level: i64, name: i64, value: i32) -> i64 { linux_setsockopt(fd, level, name, value) }
fn bind(fd: i32, address: const u8[:]) -> i64 { linux_bind(address, fd) }
// Stores the address that the socket is bound to and returns its length.
fn local_address(fd: i32, out: u8[:]) -> i64 { linux_getsockname(out, fd) }
fn listen(fd: i32, backlog: i64) -> i64 { linux_listen(fd, backlog) }
fn accept(fd: i32) -> i64 { linux_accept(fd) }
// One datagram and one system call each. receive_from returns the bytes
// received and the length of the sender's address. A datagram longer than
// `out` loses its end.
fn send_to(fd: i32, to: const u8[:], data: const u8[:], flags: i64 = 0) -> i64 { linux_sendto(data, to, fd, flags) }
fn receive_from(fd: i32, out: u8[:], from: u8[:], flags: i64 = 0) -> i64, i64 {
    let got = linux_recvfrom(out, from, fd, flags);
    if got < 0 { return got, 0; }
    return got & 0xffffffff, got >> 32;
}

// Waits for any of up to 16 descriptors. Bit i of the result stands for
// fds[i]. Zero means the time ran out. A negative time waits without limit.
fn wait(fds: const i32[:], events: i64, timeout_ms: i64) -> i64 {
    return wait_us(fds, events, if timeout_ms < 0 { -1 } else { timeout_ms * 1000 });
}
// The same with a time in microseconds.
fn wait_us(fds: const i32[:], events: i64, timeout_us: i64) -> i64 {
    assert(fds.len <= 16);
    var records: i32[32] = [0; 32];
    for fd, i in fds {
        records[2 * i] = fd;
        records[2 * i + 1] = (events & 0x7fff) as! i32;
    }
    let n = linux_poll_us(records[..2 * fds.len], timeout_us);
    if n < 0 { return n; }
    var ready: i64 = 0;
    for i in fds.len { if records[2 * i + 1] >> 16 != 0 { ready |= 1 << i; } }
    return ready;
}

fn eventfd(value: i64 = 0, flags: i64 = 0) -> i64 { linux_eventfd(value, flags) }
fn memfd(size: i64) -> i64 { linux_memfd(size) }

// A shared mapping. It lies outside the program's own memory, so programs
// read and write it with the functions below, which check every offset.
struct Shared { at: i64 = 0, len: i64 = 0, base: i64 = 0, whole: i64 = 0 }

// Maps part of a file, memfd or buffer. The offset need not start a page. A
// range past the end of the file is refused, but the file's owner can still
// shrink it later, and then touching the mapping ends the program with SIGBUS.
fn map(fd: i32, offset: i64, len: i64, writable: bool, out: Shared&) -> i64 {
    out = Shared {};
    if offset < 0 || len <= 0 { return -22; }
    let have = size(fd);
    if have < 0 { return have; }
    if len > have || offset > have - len { return -22; }
    let start = offset & ~(PAGE - 1);
    let whole = len + offset - start;
    let base = linux_map(fd, start, whole, if writable { 1 } else { 0 });
    if base < 0 { return base; }
    out = Shared { at: base + offset - start, len: len, base: base, whole: whole };
    return 0;
}
fn unmap(m: Shared&) -> i64 {
    if m.base == 0 { return 0; }
    let rc = linux_unmap(m.base, m.whole);
    m = Shared {};
    return rc;
}

inline fn place(m: const Shared&, offset: i64, n: i64) -> i64 {
    assert(offset >= 0 && n <= m.len && offset <= m.len - n);
    return m.at + offset;
}
inline fn word(m: const Shared&, offset: i64, n: i64) -> i64 {
    let at = place(m, offset, n);
    assert(at % n == 0);
    return at;
}

// Loads acquire and stores release. The other three are full barriers and
// return the value from before.
fn load32(m: const Shared&, offset: i64) -> u32 { linux_load32(word(m, offset, 4)) as! u32 }
fn load64(m: const Shared&, offset: i64) -> i64 { linux_load64(word(m, offset, 8)) }
fn store32(m: const Shared&, offset: i64, value: u32) { let _ = linux_store32(word(m, offset, 4), value); }
fn store64(m: const Shared&, offset: i64, value: i64) { let _ = linux_store64(word(m, offset, 8), value); }
fn add32(m: const Shared&, offset: i64, value: u32) -> u32 { linux_add32(word(m, offset, 4), value) as! u32 }
fn swap32(m: const Shared&, offset: i64, value: u32) -> u32 { linux_swap32(word(m, offset, 4), value) as! u32 }
fn compare_swap32(m: const Shared&, offset: i64, expected: u32, value: u32) -> u32 {
    linux_cas32(word(m, offset, 4), expected, value) as! u32
}
fn copy_in(m: const Shared&, offset: i64, out: u8[:]) { let _ = linux_copy_in(out, place(m, offset, out.len)); }
fn copy_in(m: const Shared&, offset: i64, out: f32[:]) { let _ = linux_copy_in32(out, place(m, offset, 4 * out.len)); }
fn copy_out(m: const Shared&, offset: i64, data: const u8[:]) { let _ = linux_copy_out(data, place(m, offset, data.len)); }
