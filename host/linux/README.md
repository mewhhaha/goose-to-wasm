# Linux host for wtime-aot

This host gives Goose programs compiled to Wasm network and Unix sockets,
descriptor passing, shared memory, polling and atomics on Linux. It is written
in Goose.
`wtime-aot --host` links it into a standalone executable, with no C compiler,
Rust or loader.
The [macOS host](../macos/README.md) offers the same functions on Apple silicon.

Build the host once for each processor. Only the system call numbers differ.

```sh
goosew host/linux/x64.goose --library --target wasm-direct --wasm-memory64 \
  --wasm-fixed-regions --wasm-max-pages 32 --wasm-outline -O2 -o host-x64.wasm
goosew host/linux/arm64.goose --library --target wasm-direct --wasm-memory64 \
  --wasm-fixed-regions --wasm-max-pages 32 --wasm-outline -O2 -o host-arm64.wasm
```

Copy `linux.goose` next to your program and `import linux;`. Then compile the
program once and link it for each processor:

```sh
goosew app.goose --target wasm-direct --wasm-memory64 -O2 -o app.wasm
wtime-aot app.wasm --backend x64 --host host-x64.wasm -o app-x64
wtime-aot app.wasm --backend aarch64 --host host-arm64.wasm -o app-arm64
```

The x64 program uses every feature of the processor that links it, and stops with
`Unsupported CPU ISA` on one without them. To run it on other machines, add
`--target-cpu x86-64-v3` (or `x86-64-v2` for older ones).

`--host` needs wtime v0.18.43 or later. The program's memory is limited to
16 MiB unless you pass a larger `--wasm-max-pages`, and a program that needs more
stops with `data region exhausted`. A page is 64 KiB, so `--wasm-max-pages 8192`
allows 512 MiB, enough for a few 4K frames.

## What the module offers

| Functions | Use |
| --- | --- |
| `connect_unix`, `socket_pair`, `send`, `receive` | Unix stream sockets, with up to 28 descriptors in a message |
| `socket`, `set_option`, `bind`, `local_address`, `listen`, `accept`, `send_to`, `receive_from` | UDP, TCP servers and netlink, with raw socket addresses |
| `wait`, `wait_us` | Wait for up to 16 descriptors |
| `read`, `write`, `close`, `size`, `set_nonblocking`, `eventfd`, `memfd` | Descriptors |
| `map`, `unmap`, `copy_in`, `copy_out` | Shared mappings and bulk copies |
| `load32`, `load64`, `store32`, `store64`, `add32`, `swap32`, `compare_swap32` | Words shared with other processes |
| `getpid`, `getuid`, `getenv` | Process, user and environment |

Results below zero are errno values. For the clock use the standard `os` module.
Its file functions and `os::getenv` need grants when the program starts, such as
`./app --allow-files / --allow-env '*' -- argument`.

A mapping lies outside the program's own memory, so slices can't point into it.
The functions on `Shared` check each offset and copy the bytes.

Standalone programs have one thread. wtime-aot refuses `thread_spawn` with or
without a host, so wait for several descriptors at once instead.

## Adding a call

Put the number in both `numbers.goose` files and an `export fn linux_…` in
`calls.goose`. Check every span from the program with `span` before passing it
to Linux. Some structures differ between x64 and arm64, `epoll_event` and
`stat` among them. Then declare the function in `linux.goose`.
The [wtime manual](https://github.com/mewhhaha/wtime/blob/main/docs/wtime-aot/x64-abi.md#host-modules-for-standalone-programs)
lists what a host can import.
