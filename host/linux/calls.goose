// Linux functions for Goose programs. `wtime-aot program.wasm --host` links
// this module into the program, and only this module can reach the kernel.
// Nothing here keeps state. Results below zero are errno values. A slice
// arrives as an offset into the program's memory and its number of elements.

extern fn guest_check(offset: i64, size: i64);
extern fn guest_address(offset: i64) -> i64;      // native address in the program's memory
extern fn host_address(data: u8[:]) -> i64;       // native address in this module's memory
extern fn host_syscall(number: i64, a: i64, b: i64, c: i64, d: i64, e: i64, f: i64) -> i64;
extern fn host_copy(dst: i64, src: i64, size: i64);
extern fn host_load32(at: i64) -> i64;
extern fn host_load64(at: i64) -> i64;
extern fn host_store32(at: i64, value: i64);
extern fn host_store64(at: i64, value: i64);
extern fn host_swap32(at: i64, value: i64) -> i64;
extern fn host_add32(at: i64, value: i64) -> i64;
extern fn host_cas32(at: i64, expected: i64, value: i64) -> i64;

let MAX_FDS: i64 = 28;

fn span(ptr: i64, size: i64) -> i64 {
    guest_check(ptr, size);
    return guest_address(ptr);
}

fn put(out: u8[:], at: i64, value: i64) { host_store64(host_address(out) + at, value); }
fn get(data: u8[:], at: i64) -> i64 { return host_load64(host_address(data) + at); }
fn least(a: i64, b: i64) -> i64 { return if a < b { a } else { b }; }

fn again(number: i64, a: i64, b: i64, c: i64, d: i64 = 0, e: i64 = 0, f: i64 = 0) -> i64 {
    loop {
        let rc = host_syscall(number, a, b, c, d, e, f);
        if rc != -4 { return rc; }
    }
}

export fn linux_read(ptr: i64, len: i64, fd: i64) -> i64 { return again(numbers::READ, fd, span(ptr, len), len); }
export fn linux_write(ptr: i64, len: i64, fd: i64) -> i64 { return again(numbers::WRITE, fd, span(ptr, len), len); }
export fn linux_close(fd: i64) -> i64 { return host_syscall(numbers::CLOSE, fd, 0, 0, 0, 0, 0); }
export fn linux_getpid() -> i64 { return host_syscall(numbers::GETPID, 0, 0, 0, 0, 0, 0); }
export fn linux_getuid() -> i64 { return host_syscall(numbers::GETUID, 0, 0, 0, 0, 0, 0); }
// Opens the environment that the program started with.
export fn linux_environment() -> i64 {
    let path: u8[19] = "/proc/self/environ\0";
    return again(numbers::OPENAT, -100, host_address(path[..]), 0x80000);
}
// The size of a file or memfd. Moves the file position to the end.
export fn linux_size(fd: i64) -> i64 { return host_syscall(numbers::LSEEK, fd, 0, 2, 0, 0, 0); }
export fn linux_fcntl(fd: i64, op: i64, arg: i64) -> i64 {
    // Only commands whose argument is a number: DUPFD, GETFD, SETFD, GETFL,
    // SETFL, DUPFD_CLOEXEC, ADD_SEALS and GET_SEALS.
    if (op < 0 || op > 4) && op != 1030 && op != 1033 && op != 1034 { return -22; }
    return host_syscall(numbers::FCNTL, fd, op, arg, 0, 0, 0);
}

// Each pair of i32 is a Linux pollfd: the descriptor, then the events with the
// results above them. A negative timeout waits without limit.
export fn linux_poll_us(ptr: i64, len: i64, timeout_us: i64) -> i64 {
    if len < 0 || len > 2048 || len % 2 != 0 { return -22; }
    var time: u8[16] = [0; 16];
    var wait: i64 = 0; // no limit
    if timeout_us >= 0 {
        put(time[..], 0, timeout_us / 1000000);
        put(time[..], 8, timeout_us % 1000000 * 1000);
        wait = host_address(time[..]);
    }
    return host_syscall(numbers::PPOLL, span(ptr, 4 * len), len / 2, wait, 0, 8, 0);
}

// A path starting with NUL names an abstract socket.
export fn linux_connect_unix(ptr: i64, len: i64, flags: i64) -> i64 {
    if len < 1 || len > 107 { return -36; }
    var name: u8[112] = [0; 112];
    let at = host_address(name[..]);
    host_store64(at, 1);
    host_copy(at + 2, span(ptr, len), len);
    let fd = host_syscall(numbers::SOCKET, 1, flags | 0x80001, 0, 0, 0, 0);
    if fd < 0 { return fd; }
    let size = if name[2] == 0 { len + 2 } else { len + 3 };
    let rc = again(numbers::CONNECT, fd, at, size);
    if rc < 0 { let _ = linux_close(fd); return rc; }
    return fd;
}

export fn linux_socketpair(ptr: i64, len: i64) -> i64 {
    if len != 2 { return -22; }
    return host_syscall(numbers::SOCKETPAIR, 1, 0x80001, 0, span(ptr, 8), 0, 0);
}

export fn linux_send(ptr: i64, len: i64, fds: i64, count: i64, fd: i64, flags: i64) -> i64 {
    if count < 0 || count > MAX_FDS { return -22; }
    var control: u8[128] = [0; 128];
    var iov: u8[16] = [0; 16];
    var header: u8[56] = [0; 56];
    put(iov[..], 0, span(ptr, len));
    put(iov[..], 8, len);
    put(header[..], 16, host_address(iov[..]));
    put(header[..], 24, 1);
    if count > 0 {
        put(control[..], 0, 16 + 4 * count);
        put(control[..], 8, 0x100000001); // SOL_SOCKET, SCM_RIGHTS
        host_copy(host_address(control[..]) + 16, span(fds, 4 * count), 4 * count);
        put(header[..], 32, host_address(control[..]));
        put(header[..], 40, 16 + (4 * count + 7) / 8 * 8);
    }
    return again(numbers::SENDMSG, fd, host_address(header[..]), flags | 0x4000); // MSG_NOSIGNAL
}

// Returns the byte count in the low 32 bits and the descriptor count above
// them. New descriptors are close-on-exec. If some were dropped because the
// list was full, the rest are closed and the result is -EMSGSIZE.
export fn linux_receive(ptr: i64, len: i64, fds: i64, count: i64, fd: i64, flags: i64) -> i64 {
    if count < 0 || count > MAX_FDS { return -22; }
    var control: u8[256] = [0; 256];
    var iov: u8[16] = [0; 16];
    var header: u8[56] = [0; 56];
    let out = span(fds, 4 * count);
    put(iov[..], 0, span(ptr, len));
    put(iov[..], 8, len);
    put(header[..], 16, host_address(iov[..]));
    put(header[..], 24, 1);
    put(header[..], 32, host_address(control[..]));
    put(header[..], 40, 256);
    let n = again(numbers::RECVMSG, fd, host_address(header[..]), flags | 0x40000000); // MSG_CMSG_CLOEXEC
    if n < 0 { return n; }
    let size = get(header[..], 40);
    var kept: i64 = 0;
    var lost = (get(header[..], 48) & 8) != 0; // MSG_CTRUNC
    var at: i64 = 0;
    while at + 16 <= size {
        let length = get(control[..], at);
        if length < 16 || at + length > size { break; }
        if get(control[..], at + 8) == 0x100000001 {
            for i in (length - 16) / 4 {
                let got = host_load32(host_address(control[..]) + at + 16 + 4 * i);
                if kept < count { host_store32(out + 4 * kept, got); kept += 1; }
                else { let _ = linux_close(got); lost = true; }
            }
        }
        at += (length + 7) / 8 * 8;
    }
    if lost {
        for i in kept { let _ = linux_close(host_load32(out + 4 * i)); }
        return -90;
    }
    return kept << 32 | n;
}

// Internet and netlink sockets. An address is a raw Linux sockaddr.
export fn linux_socket(domain: i64, kind: i64, protocol: i64) -> i64 {
    return host_syscall(numbers::SOCKET, domain, kind | 0x80800, protocol, 0, 0, 0); // CLOEXEC, NONBLOCK
}
export fn linux_setsockopt(fd: i64, level: i64, name: i64, value: i64) -> i64 {
    var word: u8[8] = [0; 8];
    put(word[..], 0, value);
    return host_syscall(numbers::SETSOCKOPT, fd, level, name, host_address(word[..]), 4, 0);
}
export fn linux_bind(ptr: i64, len: i64, fd: i64) -> i64 { return host_syscall(numbers::BIND, fd, span(ptr, len), len, 0, 0, 0); }
export fn linux_getsockname(ptr: i64, len: i64, fd: i64) -> i64 {
    var size: u8[8] = [0; 8];
    put(size[..], 0, len);
    let rc = host_syscall(numbers::GETSOCKNAME, fd, span(ptr, len), host_address(size[..]), 0, 0, 0);
    return if rc < 0 { rc } else { least(get(size[..], 0), len) };
}
export fn linux_listen(fd: i64, backlog: i64) -> i64 { return host_syscall(numbers::LISTEN, fd, backlog, 0, 0, 0, 0); }
export fn linux_accept(fd: i64) -> i64 { return again(numbers::ACCEPT4, fd, 0, 0, 0x80800); }
export fn linux_sendto(ptr: i64, len: i64, to: i64, size: i64, fd: i64, flags: i64) -> i64 {
    return again(numbers::SENDTO, fd, span(ptr, len), len, flags | 0x4000, span(to, size), size); // MSG_NOSIGNAL
}
// Returns the byte count in the low 32 bits and the address length above them.
export fn linux_recvfrom(ptr: i64, len: i64, from: i64, room: i64, fd: i64, flags: i64) -> i64 {
    var size: u8[8] = [0; 8];
    put(size[..], 0, room);
    let n = again(numbers::RECVFROM, fd, span(ptr, len), len, flags, span(from, room), host_address(size[..]));
    return if n < 0 { n } else { least(get(size[..], 0), room) << 32 | n };
}

export fn linux_eventfd(value: i64, flags: i64) -> i64 { return host_syscall(numbers::EVENTFD2, value, flags | 0x80000, 0, 0, 0, 0); }

export fn linux_memfd(size: i64) -> i64 {
    var name: u8[8] = [0; 8];
    let fd = host_syscall(numbers::MEMFD_CREATE, host_address(name[..]), 3, 0, 0, 0, 0); // CLOEXEC, ALLOW_SEALING
    if fd < 0 { return fd; }
    let rc = host_syscall(numbers::FTRUNCATE, fd, size, 0, 0, 0, 0);
    if rc < 0 { let _ = linux_close(fd); return rc; }
    return fd;
}

// Shared memory stays outside the program's own memory. The program keeps the
// address and length, and linux.goose checks every offset against them.
export fn linux_map(fd: i64, offset: i64, len: i64, writable: i64) -> i64 {
    return host_syscall(numbers::MMAP, 0, len, 1 | (if writable != 0 { 2 } else { 0 }), 1, fd, offset);
}
export fn linux_unmap(at: i64, len: i64) -> i64 { return host_syscall(numbers::MUNMAP, at, len, 0, 0, 0, 0); }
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
