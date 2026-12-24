// The functions of host/linux for Apple silicon, so that one program runs on
// both. See README.md. The program sees Linux conventions: error numbers,
// addresses, flags and options are translated here. Results below zero are
// Linux errno values. A slice arrives as an offset into the program's memory
// and its number of elements.

extern fn guest_check(offset: i64, size: i64);
extern fn guest_address(offset: i64) -> i64;      // native address in the program's memory
extern fn host_address(data: u8[:]) -> i64;       // native address in this module's memory
extern fn host_symbol(name: i64) -> i64;          // a libSystem function, by its zero-terminated name
extern fn host_call(function: i64, a: i64, b: i64, c: i64, d: i64, e: i64, f: i64) -> i64;
extern fn host_copy(dst: i64, src: i64, size: i64);
extern fn host_load32(at: i64) -> i64;
extern fn host_load64(at: i64) -> i64;
extern fn host_store32(at: i64, value: i64);
extern fn host_store64(at: i64, value: i64);
extern fn host_swap32(at: i64, value: i64) -> i64;
extern fn host_add32(at: i64, value: i64) -> i64;
extern fn host_cas32(at: i64, expected: i64, value: i64) -> i64;

let MAX_FDS: i64 = 28;

// The libSystem functions used here, in the order of the names below. Each is
// looked up on its first call.
let READ: i64 = 0; let WRITE: i64 = 1; let CLOSE: i64 = 2; let GETPID: i64 = 3; let GETUID: i64 = 4;
let FCNTL: i64 = 5; let LSEEK: i64 = 6; let PIPE: i64 = 7; let POLL: i64 = 8; let USLEEP: i64 = 9;
let NSGETENVIRON: i64 = 10; let ERROR: i64 = 11; let SOCKET: i64 = 12; let CONNECT: i64 = 13;
let SOCKETPAIR: i64 = 14; let SENDMSG: i64 = 15; let RECVMSG: i64 = 16; let SETSOCKOPT: i64 = 17;
let BIND: i64 = 18; let GETSOCKNAME: i64 = 19; let LISTEN: i64 = 20; let ACCEPT: i64 = 21;
let SENDTO: i64 = 22; let RECVFROM: i64 = 23; let MKSTEMP: i64 = 24; let UNLINK: i64 = 25;
let FTRUNCATE: i64 = 26; let MMAP: i64 = 27; let MUNMAP: i64 = 28; let SIGNAL: i64 = 29;
let NAMES: u8[] = "read write close getpid getuid fcntl lseek pipe poll usleep _NSGetEnviron __error socket connect socketpair sendmsg recvmsg setsockopt bind getsockname listen accept sendto recvfrom mkstemp unlink ftruncate mmap munmap signal ";
var functions: i64[30] = [0; 30];

fn find(which: i64) -> i64 {
    var name: u8[32] = [0; 32];
    var word: i64 = 0;
    var size: i64 = 0;
    for b in NAMES {
        if b == ' ' {
            if word == which { break; }
            word += 1;
        } else if word == which { name[size] = b; size += 1; }
    }
    let at = host_symbol(host_address(name[..]));
    assert(at != 0);
    functions[which] = at;
    return at;
}
fn raw(which: i64, a: i64, b: i64, c: i64, d: i64, e: i64, f: i64) -> i64 {
    var at = functions[which];
    if at == 0 { at = find(which); }
    return host_call(at, a, b, c, d, e, f);
}

// The Linux number of an error.
fn error() -> i64 {
    let e = host_load32(raw(ERROR, 0, 0, 0, 0, 0, 0));
    if e >= 38 && e <= 61 { return -(e + 50); }  // ENOTSOCK to ECONNREFUSED, in the same order
    if e == 11 { return -35; }   // EDEADLK
    if e == 35 { return -11; }   // EAGAIN
    if e == 36 { return -115; }  // EINPROGRESS
    if e == 37 { return -114; }  // EALREADY
    if e == 62 { return -40; }   // ELOOP
    if e == 63 { return -36; }   // ENAMETOOLONG
    if e == 64 { return -112; }  // EHOSTDOWN
    if e == 65 { return -113; }  // EHOSTUNREACH
    if e == 66 { return -39; }   // ENOTEMPTY
    if e == 77 { return -37; }   // ENOLCK
    if e == 78 { return -38; }   // ENOSYS
    if e == 84 { return -75; }   // EOVERFLOW
    if e == 102 { return -95; }  // EOPNOTSUPP
    return if e < 35 { -e } else { -5 };  // EIO for the rest
}
// Functions that return a long or an address, and -1 on failure.
fn wide(which: i64, a: i64, b: i64, c: i64, d: i64 = 0, e: i64 = 0, f: i64 = 0) -> i64 {
    loop {
        let rc = raw(which, a, b, c, d, e, f);
        if rc != -1 { return rc; }
        let failed = error();
        if failed != -4 { return failed; }  // EINTR
    }
}
// The same for an int. The upper half of its register is undefined.
fn plain(which: i64, a: i64 = 0, b: i64 = 0, c: i64 = 0, d: i64 = 0, e: i64 = 0) -> i64 {
    let rc = raw(which, a, b, c, d, e, 0) << 32 >> 32;
    return if rc == -1 { error() } else { rc };
}
fn again(which: i64, a: i64, b: i64 = 0, c: i64 = 0) -> i64 {
    loop {
        let rc = plain(which, a, b, c);
        if rc != -4 { return rc; }
    }
}

fn span(ptr: i64, size: i64) -> i64 {
    guest_check(ptr, size);
    return guest_address(ptr);
}
fn put(out: u8[:], at: i64, value: i64) { host_store64(host_address(out) + at, value); }
fn put32(out: u8[:], at: i64, value: i64) { host_store32(host_address(out) + at, value); }
fn get32(data: u8[:], at: i64) -> i64 { return host_load32(host_address(data) + at); }
fn least(a: i64, b: i64) -> i64 { return if a < b { a } else { b }; }

// Makes a new descriptor close-on-exec and keeps a socket from raising SIGPIPE,
// which Linux does with flags in the call that creates it.
fn prepare(fd: i64, socket: bool, nonblocking: bool) -> i64 {
    if fd < 0 { return fd; }
    let _ = plain(FCNTL, fd, 2, 1);  // F_SETFD, FD_CLOEXEC
    if socket { quiet(fd); }
    let flags = plain(FCNTL, fd, 3);
    let _ = plain(FCNTL, fd, 4, if nonblocking { flags | 4 } else { flags & ~4 });
    return fd;
}
// Makes sending through a closed socket fail instead of raising SIGPIPE. The
// option is refused for a socket whose other end is already closed. Only then
// the whole program ignores the signal.
fn quiet(fd: i64) {
    if option(fd, 0xffff, 0x1022, 1) == -22 { let _ = raw(SIGNAL, 13, 1, 0, 0, 0, 0); }  // SO_NOSIGPIPE, SIG_IGN
}
fn option(fd: i64, level: i64, name: i64, value: i64) -> i64 {
    var word: u8[8] = [0; 8];
    put(word[..], 0, value);
    return plain(SETSOCKOPT, fd, level, name, host_address(word[..]), 4);
}

export fn linux_read(ptr: i64, len: i64, fd: i64) -> i64 { return wide(READ, fd, span(ptr, len), len); }
export fn linux_write(ptr: i64, len: i64, fd: i64) -> i64 { return wide(WRITE, fd, span(ptr, len), len); }
export fn linux_close(fd: i64) -> i64 { return plain(CLOSE, fd); }
export fn linux_getpid() -> i64 { return plain(GETPID); }
export fn linux_getuid() -> i64 { return plain(GETUID) & 0xffffffff; }
// A pipe that holds the environment, as /proc/self/environ would. It takes
// 64 KiB, and a larger environment is refused rather than cut.
export fn linux_environment() -> i64 {
    var ends: u8[8] = [0; 8];
    let rc = plain(PIPE, host_address(ends[..]));
    if rc < 0 { return rc; }
    let out = prepare(get32(ends[..], 0), false, false);
    let into = prepare(get32(ends[..], 4), false, true);
    var failed: i64 = 0;
    var entry = host_load64(raw(NSGETENVIRON, 0, 0, 0, 0, 0, 0));
    loop {
        let text = host_load64(entry);
        if text == 0 { break; }
        var size: i64 = 1;
        while host_load32(text + size - 1 & ~3) >> ((text + size - 1 & 3) * 8) & 255 != 0 { size += 1; }
        var sent: i64 = 0;
        while sent < size && failed == 0 {
            let n = wide(WRITE, into, text + sent, size - sent);
            if n < 0 { failed = -7; } else { sent += n; }  // E2BIG
        }
        if failed != 0 { break; }
        entry += 8;
    }
    let _ = linux_close(into);
    if failed != 0 { let _ = linux_close(out); return failed; }
    return out;
}
// The size of a file or memfd. Moves the file position to the end.
export fn linux_size(fd: i64) -> i64 { return wide(LSEEK, fd, 0, 2); }
export fn linux_fcntl(fd: i64, op: i64, arg: i64) -> i64 {
    if op == 3 {  // F_GETFL
        let flags = plain(FCNTL, fd, 3);
        if flags < 0 { return flags; }
        return flags & 3 | (if flags & 4 != 0 { 0x800 } else { 0 }) | (if flags & 8 != 0 { 0x400 } else { 0 });
    }
    if op == 4 { return plain(FCNTL, fd, 4, (if arg & 0x800 != 0 { 4 } else { 0 }) | (if arg & 0x400 != 0 { 8 } else { 0 })); }
    if op == 1030 { return plain(FCNTL, fd, 67, arg); }  // F_DUPFD_CLOEXEC
    if op < 0 || op > 2 { return -22; }                  // there are no seals
    return plain(FCNTL, fd, op, arg);
}

// Each pair of i32 is a pollfd, laid out as on Linux with the same events. A
// negative timeout waits without limit. poll counts milliseconds here, so the
// last part of a finer timeout is slept, and an event in it is seen at its end.
export fn linux_poll_us(ptr: i64, len: i64, timeout_us: i64) -> i64 {
    if len < 0 || len > 2048 || len % 2 != 0 { return -22; }
    let records = span(ptr, 4 * len);
    let ready = plain(POLL, records, len / 2, if timeout_us < 0 { -1 } else { least(timeout_us / 1000, 0x7fffffff) });
    if ready != 0 || timeout_us < 0 || timeout_us % 1000 == 0 { return ready; }
    let _ = plain(USLEEP, timeout_us % 1000);
    return plain(POLL, records, len / 2, 0);
}

// There are no abstract sockets here, so a path starting with NUL is refused.
export fn linux_connect_unix(ptr: i64, len: i64, flags: i64) -> i64 {
    if len < 1 || len > 103 { return -36; }
    var name: u8[112] = [0; 112];
    let at = host_address(name[..]);
    host_copy(at + 2, span(ptr, len), len);
    if name[2] == 0 { return -111; }  // ECONNREFUSED
    name[0] = 106;
    name[1] = 1;
    let fd = prepare(plain(SOCKET, 1, 1), true, flags & 0x800 != 0);
    if fd < 0 { return fd; }
    let rc = again(CONNECT, fd, at, 106);
    if rc < 0 { let _ = linux_close(fd); return rc; }
    return fd;
}

export fn linux_socketpair(ptr: i64, len: i64) -> i64 {
    if len != 2 { return -22; }
    let out = span(ptr, 8);
    let rc = plain(SOCKETPAIR, 1, 1, 0, out);
    if rc < 0 { return rc; }
    for i in 2 { let _ = prepare(host_load32(out + 4 * i), true, false); }
    return 0;
}

// Only MSG_PEEK, MSG_DONTWAIT and MSG_WAITALL have an equivalent.
fn message_flags(flags: i64) -> i64 {
    return flags & 2 | (if flags & 0x40 != 0 { 0x80 } else { 0 }) | (if flags & 0x100 != 0 { 0x40 } else { 0 });
}

export fn linux_send(ptr: i64, len: i64, fds: i64, count: i64, fd: i64, flags: i64) -> i64 {
    if count < 0 || count > MAX_FDS { return -22; }
    var control: u8[128] = [0; 128];
    var iov: u8[16] = [0; 16];
    var header: u8[48] = [0; 48];
    put(iov[..], 0, span(ptr, len));
    put(iov[..], 8, len);
    put(header[..], 16, host_address(iov[..]));
    put32(header[..], 24, 1);
    if count > 0 {
        put32(control[..], 0, 12 + 4 * count);
        put32(control[..], 4, 0xffff);  // SOL_SOCKET
        put32(control[..], 8, 1);       // SCM_RIGHTS
        host_copy(host_address(control[..]) + 12, span(fds, 4 * count), 4 * count);
        put(header[..], 32, host_address(control[..]));
        put32(header[..], 40, 12 + 4 * count);
    }
    return wide(SENDMSG, fd, host_address(header[..]), message_flags(flags));
}

// Returns the byte count in the low 32 bits and the descriptor count above
// them. New descriptors are close-on-exec. If some were dropped because the
// list was full, the rest are closed and the result is -EMSGSIZE.
export fn linux_receive(ptr: i64, len: i64, fds: i64, count: i64, fd: i64, flags: i64) -> i64 {
    if count < 0 || count > MAX_FDS { return -22; }
    var control: u8[256] = [0; 256];
    var iov: u8[16] = [0; 16];
    var header: u8[48] = [0; 48];
    let out = span(fds, 4 * count);
    put(iov[..], 0, span(ptr, len));
    put(iov[..], 8, len);
    put(header[..], 16, host_address(iov[..]));
    put32(header[..], 24, 1);
    put(header[..], 32, host_address(control[..]));
    put32(header[..], 40, 256);
    let n = wide(RECVMSG, fd, host_address(header[..]), message_flags(flags));
    if n < 0 { return n; }
    let size = get32(header[..], 40);
    var kept: i64 = 0;
    var lost = get32(header[..], 44) & 0x20 != 0;  // MSG_CTRUNC
    var at: i64 = 0;
    while at + 12 <= size {
        let length = get32(control[..], at);
        if length < 12 || at + length > size { break; }
        if get32(control[..], at + 4) == 0xffff && get32(control[..], at + 8) == 1 {
            for i in (length - 12) / 4 {
                let got = get32(control[..], at + 12 + 4 * i);
                let _ = plain(FCNTL, got, 2, 1);  // F_SETFD, FD_CLOEXEC
                quiet(got);
                if kept < count { host_store32(out + 4 * kept, got); kept += 1; }
                else { let _ = linux_close(got); lost = true; }
            }
        }
        at += (length + 3) / 4 * 4;
    }
    if lost {
        for i in kept { let _ = linux_close(host_load32(out + 4 * i)); }
        return -90;
    }
    return kept << 32 | n;
}

// Internet sockets. The program's addresses are Linux sockaddrs, which differ
// in their first two bytes: here these are a length and the family.
export fn linux_socket(domain: i64, kind: i64, protocol: i64) -> i64 {
    if domain != 2 && domain != 10 { return -97; }  // EAFNOSUPPORT
    return prepare(plain(SOCKET, if domain == 10 { 30 } else { 2 }, kind, protocol), true, true);
}
// Copies an address into `name` and returns its native address, or 0 if it is empty.
fn address_in(ptr: i64, len: i64, name: u8[:]) -> i64 {
    if len == 0 { return 0; }
    let at = host_address(name);
    host_copy(at, span(ptr, len), len);
    let family = name[0] | (name[1] as i64) << 8;
    name[0] = len as! u8;
    name[1] = if family == 10 { 30 } else { (family & 255) as! u8 };
    return at;
}
// Copies as much of an address of `size` bytes as fits and returns the count.
fn address_out(name: u8[:], size: i64, ptr: i64, room: i64) -> i64 {
    let out = span(ptr, room);
    let n = least(size, room);
    if size >= 2 { name[0] = if name[1] == 30 { 10 } else { name[1] }; name[1] = 0; }
    host_copy(out, host_address(name), n);
    return n;
}

// The level and name of the Linux options that have an equivalent, by level
// and name: 1000 * level + name.
fn option_name(which: i64) -> i64, i64 {
    if which == 1002 { return 0xffff, 4; }        // SO_REUSEADDR
    if which == 1006 { return 0xffff, 0x20; }     // SO_BROADCAST
    if which == 1007 { return 0xffff, 0x1001; }   // SO_SNDBUF
    if which == 1008 { return 0xffff, 0x1002; }   // SO_RCVBUF
    if which == 1009 { return 0xffff, 8; }        // SO_KEEPALIVE
    if which == 1015 { return 0xffff, 0x200; }    // SO_REUSEPORT
    if which == 1 { return 0, 3; }                // IP_TOS
    if which == 2 { return 0, 4; }                // IP_TTL
    if which == 10 { return 0, 28; }              // IP_MTU_DISCOVER, IP_DONTFRAG
    if which == 33 { return 0, 10; }              // IP_MULTICAST_TTL
    if which == 34 { return 0, 11; }              // IP_MULTICAST_LOOP
    if which == 6001 { return 6, 1; }             // TCP_NODELAY
    if which == 6004 { return 6, 0x10; }          // TCP_KEEPIDLE, TCP_KEEPALIVE
    if which == 6005 { return 6, 0x101; }         // TCP_KEEPINTVL
    if which == 6006 { return 6, 0x102; }         // TCP_KEEPCNT
    if which == 41016 { return 41, 4; }           // IPV6_UNICAST_HOPS
    if which == 41018 { return 41, 10; }          // IPV6_MULTICAST_HOPS
    if which == 41019 { return 41, 11; }          // IPV6_MULTICAST_LOOP
    if which == 41023 { return 41, 62; }          // IPV6_MTU_DISCOVER, IPV6_DONTFRAG
    if which == 41026 { return 41, 27; }          // IPV6_V6ONLY
    if which == 41067 { return 41, 36; }          // IPV6_TCLASS
    return -1, 0;
}
export fn linux_setsockopt(fd: i64, level: i64, name: i64, value: i64) -> i64 {
    if name < 0 || name > 999 || level < 0 || level > 999 { return -92; }  // ENOPROTOOPT
    let which = 1000 * level + name;
    let to, as_name = option_name(which);
    if to < 0 { return -92; }
    // Linux has four ways to treat fragments. Those from 2 on forbid them.
    let mtu = which == 10 || which == 41023;
    return option(fd, to, as_name, if mtu { if value >= 2 { 1 } else { 0 } } else { value });
}
export fn linux_bind(ptr: i64, len: i64, fd: i64) -> i64 {
    if len < 2 || len > 128 { return -22; }
    var name: u8[128] = [0; 128];
    return plain(BIND, fd, address_in(ptr, len, name[..]), len);
}
export fn linux_getsockname(ptr: i64, len: i64, fd: i64) -> i64 {
    var name: u8[128] = [0; 128];
    var size: u8[8] = [128, 0, 0, 0, 0, 0, 0, 0];
    let rc = plain(GETSOCKNAME, fd, host_address(name[..]), host_address(size[..]));
    return if rc < 0 { rc } else { address_out(name[..], least(get32(size[..], 0), 128), ptr, len) };
}
export fn linux_listen(fd: i64, backlog: i64) -> i64 { return plain(LISTEN, fd, backlog); }
export fn linux_accept(fd: i64) -> i64 { return prepare(again(ACCEPT, fd), true, true); }
export fn linux_sendto(ptr: i64, len: i64, to: i64, size: i64, fd: i64, flags: i64) -> i64 {
    if size < 0 || size > 128 { return -22; }
    var name: u8[128] = [0; 128];
    return wide(SENDTO, fd, span(ptr, len), len, message_flags(flags), address_in(to, size, name[..]), size);
}
// Returns the byte count in the low 32 bits and the address length above them.
export fn linux_recvfrom(ptr: i64, len: i64, from: i64, room: i64, fd: i64, flags: i64) -> i64 {
    var name: u8[128] = [0; 128];
    var size: u8[8] = [128, 0, 0, 0, 0, 0, 0, 0];
    let n = wide(RECVFROM, fd, span(ptr, len), len, message_flags(flags), host_address(name[..]), host_address(size[..]));
    return if n < 0 { n } else { address_out(name[..], least(get32(size[..], 0), 128), from, room) << 32 | n };
}

export fn linux_eventfd(value: i64, flags: i64) -> i64 { return -38; }  // ENOSYS

// An unnamed file, because shared memory objects here come in whole pages.
export fn linux_memfd(size: i64) -> i64 {
    var name: u8[24] = [0; 24];
    for b, i in "/tmp/goose-XXXXXX" { name[i] = b; }
    let at = host_address(name[..]);
    let fd = prepare(plain(MKSTEMP, at), false, false);
    if fd < 0 { return fd; }
    let _ = plain(UNLINK, at);
    let rc = again(FTRUNCATE, fd, size);
    if rc < 0 { let _ = linux_close(fd); return rc; }
    return fd;
}

// Shared memory stays outside the program's own memory. The program keeps the
// address and length, and linux.goose checks every offset against them.
export fn linux_map(fd: i64, offset: i64, len: i64, writable: i64) -> i64 {
    return wide(MMAP, 0, len, 1 | (if writable != 0 { 2 } else { 0 }), 1, fd, offset);
}
export fn linux_unmap(at: i64, len: i64) -> i64 { return plain(MUNMAP, at, len); }
export fn linux_copy_in(ptr: i64, len: i64, at: i64) -> i64 { host_copy(span(ptr, len), at, len); return len; }
// The same for f32 or 32-bit integers.
export fn linux_copy_in32(ptr: i64, len: i64, at: i64) -> i64 {
    if len < 0 || len > 0x1fffffffffffffff { return -22; }
    host_copy(span(ptr, 4 * len), at, 4 * len);
    return len;
}
export fn linux_copy_out(ptr: i64, len: i64, at: i64) -> i64 { host_copy(at, span(ptr, len), len); return len; }
export fn linux_load32(at: i64) -> i64 { return host_load32(at); }
export fn linux_load64(at: i64) -> i64 { return host_load64(at); }
export fn linux_store32(at: i64, value: i64) -> i64 { host_store32(at, value); return 0; }
export fn linux_store64(at: i64, value: i64) -> i64 { host_store64(at, value); return 0; }
export fn linux_swap32(at: i64, value: i64) -> i64 { return host_swap32(at, value); }
export fn linux_add32(at: i64, value: i64) -> i64 { return host_add32(at, value); }
export fn linux_cas32(at: i64, expected: i64, value: i64) -> i64 { return host_cas32(at, expected, value); }
