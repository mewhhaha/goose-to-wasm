# Goose Wasm source maps for time travel

Use a checked, single-threaded build and the matching wtime replay host.

```sh
goosew worker.goose --target wasm-direct -O0 --wasm-debug-map -o worker.wasm
goose-tools debug worker.wasm --input 7
```

This opt-in build requires a `goose.debug_point(i32)` import with no results.
It emits serially and disables cache reuse and watch mode. Ordinary builds
retain the original ABI. A debug binary contains source paths, identifiers
and excerpts that may be sensitive.

## Stops and bindings

Each probe carries a zero-based row index and runs **before** its statement.
The index survives changes in final Wasm layout. A loop body gets a stop
on each iteration. A same-line expression arm such as the literal in
`if urgent { 2 } else { 1 }` shares the containing statement's stop.
A nested block keeps its outer bindings and removes its own on exit.
Parameters are visible on entry. A declaration appears after its initializer.
The same name may refer to several symbols, in outer-to-inner order.
Symbol identity is local to one compilation.

The emitter covers blocks of functions outside the standard library, and their
parameters, loop bindings and declarations of a scalar type. Just before a stop the
module copies each value to a local of its own, so it doesn't matter where the
program keeps it. Arrays, structs and references aren't shown. Code of the library,
code that runs before `main`, and steps inside an expression have no stops. Functions
are not compiled into their callers, and the memory has 64 MiB unless
`--wasm-max-pages` says otherwise, which is what wtime's replay allows.

## Version 2 layout

One custom section named `goose.debug.v2` holds consecutive rows to the
end of the payload. Every integer is unsigned LEB128. Strings are Wasm
names, each with a byte length followed by UTF-8 bytes.

| Field in wire order | Encoding |
| --- | --- |
| Source location | Path string, one-based line |
| Function | Module function index including imports, display name string |
| Entry | 1 for the first statement of a function invocation, 0 otherwise |
| Preview | Up to 240 bytes of the source line, printable ASCII with tabs converted to spaces and other bytes replaced by `?` |
| Visible bindings | Repeated nonzero slot plus name string, scalar tag and nonzero symbol key |
| End of row | Slot zero |

A nonzero slot encodes the Wasm local index plus one, including parameters.
The scalar tags in order from 1 to 11 are `bool`, `i8`, `i16`, `i32`, `i64`,
`u8`, `u16`, `u32`, `u64`, `f32`, `f64`. The interpreter validates physical
slot types when it observes a probe. Limits are 4,096 rows, 64 mapped
bindings per row and 1 MiB of row data. The worker host also bounds the
whole module and accepts only printable ASCII labels of at most 512 bytes.
It never opens a path supplied by a map.

The new reader also accepts old `goose.debug.v1` artifacts with their
original outer-block i64-only metadata. Use a v2-aware host for new builds.
The qualification suite includes an independent decoder in
`tests/test_wasm_debug_map.py`. The companion goose-tools tests exercise
the emitted probes through the actual debugger.
