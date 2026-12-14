# `goose-wtime-aot`: Native x86-64 `wtime-aot` Host for Direct Goose & `squid-lang`

`goose-wtime-aot` compiles and runs Direct Goose Wasm32/Wasm64 modules — including multi-import `squid-lang` and 24-import `selfhost` — using [`mewhhaha/wtime`](https://github.com/mewhhaha/wtime)'s pure-Rust x86-64 AOT compiler (`wtime-aot-host` / `StoreCdylib`) with zero Clang, zero LLVM, and zero Wasmtime dependencies.

## Build

The runner and the optional in-process compiler library both use [wtime v0.14.0 at `d318013`](https://github.com/mewhhaha/wtime/commit/d318013ea4863676addffbe58f77108d2a53c314). Build with Rust 1.99 or later.

```sh
cargo +1.99.1 build --locked --release --manifest-path host/wtime-aot/Cargo.toml
cargo +1.99.1 build --locked --release --manifest-path host/wtime-aot-ffi/Cargo.toml
```

Use `host/wtime-aot/target/release/goose-wtime-aot` to **run** a Wasm module. To **build** a standalone Linux executable with `goosew --target aot-x64`, set `GOOSEW_WTIME_AOT_LIB` to the absolute path of `host/wtime-aot-ffi/target/release/libgoose_wtime_aot.so`. Unset `WTIME_AOT_BIN` first because it selects an external CLI. See the [self-build comparison](../../bench/results/2026-12-12/wtime-refresh/README.md).

## Usage

```sh
goose-wtime-aot module.wasm [--entry NAME] [--fast] [--cache PATH] [--inc-cache DIR]
                [--memory-limit-mib N] [--timing-json PATH] [-- program arguments...]
```

- `--entry NAME`: invoke exported function `NAME` after `_start` (for example `--entry squid_goose_main` for `squid-lang` compiled with `--library --reachable-program`).
- `--fast`: disable Stage 2 AOT optimizations (`OptLevel::None`) for faster cold compilation.
- `--cache PATH`: serialize the compiled native `StoreCdylib` ELF `.so` beside a SHA-256 stamp (`PATH.stamp`) and reuse it when the `.wasm` bytes and optimization mode match.
- `--inc-cache DIR`: enable per-function content-addressed x86-64 incremental caching (`DIR/x64-inc`) so edited modules recompile only modified Wasm functions and relink unchanged functions directly into full O2 native machine code. Automatically passed as `<cache-dir>/wtime-aot-inc` when running `goosew --cache-dir DIR --runner wtime-aot --run`.
- `--memory-limit-mib N` sets the linear memory limit in MiB for each instance, including each worker. The default is 16,384 MiB (16 GiB). The module’s own memory maximum still applies.
- `--timing-json PATH`: write engine timings (`compile_ns`, `instantiate_ns`, `run_ns`, `compile_instantiate_ns`, `start_function_ns`, `engine_total_ns`).

For a sequence of edited modules, pass a newline-delimited file or FIFO with
`--module-list FILE` in place of the module argument. Paths are read relative
to the working directory. The runner reuses the engine and incremental cache
identity. Each module gets a fresh store, instance, argument zero, handles and
guest memory. Guest arguments and standard input are available as usual. The
first guest failure stops the sequence and supplies the exit status.
`--timing-json` writes one complete JSON object per invocation, in order.

```sh
goose-wtime-aot --module-list edits.txt --inc-cache .aot --entry squid_goose_main \
  --timing-json timings.jsonl -- --help
```

## Rebuild the compiler inside wtime-aot

The standard Wasm compiler below runs its compilation stages serially. To use `--jobs auto` with this host, build the [optional two-job compiler](../../selfhost/wasm-jobs/README.md).

Each worker runs on a host thread with its own Wasm memory. The host releases the temporary argument buffer after copying it into the worker. [Self-build measurements](../../bench/results/2026-12-12/cow-jobs/README.md) compare peak memory and time with experimental copy-on-write mappings.

From the repository root, build a Wasm64 compiler with enough space for its
fixed data regions. Then use that compiler to compile the same sources again.
This assumes a current native `goosew` on PATH and the release host built above.

```sh
mkdir -p build/self-compile
set -- selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 -O2
GOOSEW_DAEMON=0 goosew "$@" -o build/self-compile/goosew.wasm
host/wtime-aot/target/release/goose-wtime-aot build/self-compile/goosew.wasm \
  --memory-limit-mib 262144 --timing-json build/self-compile/time.json \
  -- "$@" -o build/self-compile/rebuilt.wasm
cmp build/self-compile/goosew.wasm build/self-compile/rebuilt.wasm
```

The two limits allow 256 GiB of **virtual** memory on a 64-bit host. Keep
the small initial memory so untouched pages stay sparse. The compiler uses
only parts of its fixed regions, which are spread throughout the address
space. Raising the host limit alone cannot enlarge regions in a module that
was built with a smaller maximum. Set this higher bound only for trusted
workloads with sufficient address space. See the [full-build measurements](../../bench/results/2026-12-11/selfhost-wtime-aot/README.md)
for resident memory and the difference between cold and precompiled runs.

### Experimental cold runner

For one-off compiler rebuilds on Linux x86-64, try [FastCompile](../../bench/results/2026-12-13/worker-arrays/README.md). It lowers each function independently after validation, including Memory64 functions. This cuts the time before the program starts. The generated code can be slower, particularly inside tight loops. Keep the standard runner for long-running programs.

```sh
python3 -B host/wtime-aot/cold/build.py --quick --check
python3 -B selfhost/wasm-jobs/build.py --compiler build/bin/goosew \
  --pipeline --outline --bundled-host --worker-arrays -o build/jobs.wasm
GOOSEW_DAEMON=0 host/wtime-aot/target/release/goose-wtime-aot-quick \
  --threads 8 --memory-limit-mib 262144 --timing-json build/cold.json build/jobs.wasm -- \
  selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 \
  -O2 --jobs 3 --wasm-stats build/rebuild.json -o build/rebuilt.wasm
```

The [builder](cold/build.py) reads the wtime revision from `Cargo.lock` and applies the [runner patch](cold/host.patch) in a temporary directory. With `--quick` it selects [FastCompile](https://github.com/mewhhaha/wtime/pull/4), now part of wtime, and applies the [experimental engine patch](cold/quick.patch) for [disjoint memory copies](https://github.com/mewhhaha/wtime/pull/5). Without `--quick` it builds the earlier [ShortRun](../../bench/results/2026-12-12/wtime-013/README.md#running-the-portable-compiler) runner named `goose-wtime-aot-cold`. The main runner and the compiler's `-O2` setting stay unchanged.

The [compiler builder](../../selfhost/wasm-jobs/README.md#transferring-compiler-tables)
uses two additional imports to transfer large arrays. Rebuild the runner when
upgrading from older versions. The output program uses the standard ABI by default.

Use Git, tar, GNU patch and Rust 1.99.1. The optional `--check` runs the selected engine tests with Rust 1.99.0. Pass `--wtime /path/to/wtime` to read the pinned commit from an existing checkout, or `-o PATH` to select the binary location. The experimental modes apply only to eligible uncached modules. `--fast`, `--cache` and `--inc-cache` keep their usual optimization choices. Give each runner its own cache paths.
