# Experimental direct Wasm source map

`--wasm-debug-map` opts a checked `--target wasm-direct -O0` build into
instrumentation for the wtime worker debugger. It adds a required
`goose.debug_point(i32)` import returning nothing. Use the matching debug host.
Ordinary builds retain the existing ABI. The emitter runs serially with build
cache reuse and watch mode disabled for this option.

Before an emitted statement in the outer block of a non-library, non-coroutine
function, the compiler calls the probe with a zero-based row index. The map
survives subsequent body layout changes because it references calls, not raw
byte offsets. Rows in the `goose.debug.v1` custom section run to the end of
the payload. Each contains a Wasm name for the source path, one-based line,
module function index including imports, then pairs of one-based Wasm local
slot and name, terminated by slot zero. Integers are unsigned LEB128. The
first version maps only prior simple i64 declarations held in value slots in
that block. Parameters, aggregates, memory-resident locals, nested scopes and
optimized code are outside this experiment.

The companion goose-tools `tests/debug/build.sh` compiles the sample in both
modes and checks that optimized instrumentation fails. Its launcher tests
exercise source lines, slot values, rewind and malformed metadata.
