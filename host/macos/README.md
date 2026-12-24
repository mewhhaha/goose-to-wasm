# macOS host for wtime-aot

This host offers the functions of the [Linux host](../linux/README.md) on Apple
silicon, so one Goose program runs on both. The program still imports
`linux.goose` from `host/linux` and uses Linux conventions. The host translates
error numbers, addresses, flags and socket options.

```sh
goosew host/macos/arm64.goose --library --target wasm-direct --wasm-memory64 \
  --wasm-fixed-regions --wasm-max-pages 32 --wasm-outline -O2 -o host-macos.wasm
wtime-aot app.wasm --backend aarch64-macos --host host-macos.wasm -o app-macos
```

You can link it on Linux too. It needs a wtime newer than v0.18.43, and the
program needs macOS 12 or later. The executable carries only an ad-hoc
signature, and macOS quarantines files downloaded through a browser.

## Differences from Linux

| Function | On macOS |
| --- | --- |
| `eventfd` | Not available. Returns `-38`. Use `socket_pair` instead |
| `socket` with `NETLINK` | Not available. Returns `-97` |
| `connect_unix` | No abstract names (`-111`), and paths have at most 103 bytes |
| `set_option` | Knows the common socket, IP, IPv6 and TCP options. The rest return `-92` |
| `wait_us` | An event in the last part of a millisecond is seen when the time is up |
| `memfd` | An unnamed file in `/tmp`, without seals |
| `getenv` | Fails if the whole environment is larger than 64 KiB |

To add a function, put its libSystem name in `NAMES` and its position in a
constant, then write an `export fn linux_…` with the signature that
`host/linux/calls.goose` has.
