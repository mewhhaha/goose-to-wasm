# Goose to Wasm guide

Run commands from the repository root. Bootstrap needs Python 3 and a native C compiler; Clang is the default. Running Wasm examples needs Node, or the optional Wasmtime host below.

## Build and run

```sh
python scripts/bootstrap.py --verify
python scripts/goose_wasm.py build examples/squares.goose -o build/squares.wasm
node scripts/run_wasm.mjs build/squares.wasm
```

The example prints `sum=140`. Bootstrap installs the `goosew` compiler and standard library in `build/bin` (named `goosew` to avoid colliding with upstream C++ `goose`; symlink or rename it if you prefer `goose`). It uses the checked-in C seed and verifies generated C across compiler generations. See [bootstrap details](../selfhost/README.md).

To distribute a smaller Wasm module, install Binaryen (`wasm-opt` on your path) and compact the emitted file.

```sh
python scripts/goose_wasm.py compact build/squares.wasm -o build/squares.release.wasm
```

The default `balanced` profile folds common branch endings and gives frequently referenced functions shorter indexes. Use `--profile size` for Binaryen’s more expensive `-Oz` pass. Both profiles accept Goose memory32 and memory64 modules and copy the original bytes if optimization would enlarge the file. Keep the original for debugging with function names. [Size and runtime measurements with Binaryen 133](../bench/results/2026-11-20/compact-releases/README.md)

Build a native executable using the same compiler's C backend:

```sh
python scripts/goose_wasm.py build examples/squares.goose \
  --backend native -o build/squares-native
./build/squares-native
```

Use `--goose` and `--stdlib` to select a compiler and library, `--cc` to select the native C compiler, and `-O0`, `-O1`, or `-O2` to choose optimization. Native builds compile the runtime once per C compiler and flags, cached under `build/cache/native-runtime`, and split large programs into C units that compile in parallel; `--jobs N` sets the unit count, and `--jobs 1` compiles one C file with the runtime embedded. Run `python scripts/goose_wasm.py build --help` for the remaining options. The direct backend emits Wasm without a C compiler; native output compiles generated C.

Every function in your own source files is checked, including functions the program never calls. Modules found through `--stdlib` are libraries: the compiler parses and checks a library function only when the program reaches it, so an error inside an unused library function is not reported.

## Choosing Wasm data stacks

Ordinary Wasm32 and Wasm64 builds use **pooled stacks**. Each live data stack
can grow on demand in its own range of one Wasm memory. You can skip the region
profiling step. The default total budget is 16 MiB. Increase `--wasm-max-pages`
for larger programs.

When one memory can't give every stack as much room as a memory of its own
would, the compiler uses `--portable` stacks. Their engine must support
multi-memory and tail calls.

A large `--wasm-max-pages` can cause this, because every stack must be able to
use the whole budget. Those programs can run several times slower. For Wasm64,
one budget for each stack, plus one more, has to fit in 16 GiB. If yours doesn't,
`goosew` prints a warning with the largest budget that fits. Lower the budget or
use `--wasm-sparse-stacks`, or silence the warning with `--portable`. A font shaper with 27 stacks
took 171 ms at `--wasm-max-pages 65536`, 52 ms at 8192 and 56 ms with sparse
stacks (`wtime-aot` v0.18.39).

| Build | Default | Override |
| --- | --- | --- |
| Direct Wasm, either pointer width | Pooled in one memory | `--portable` uses separate memories, `--wasm-sparse-stacks` selects sparse Wasm64 |
| AOT x64 or AArch64, Wasm32 | Pooled in one memory | `--wasm-sparse-stacks` selects sparse Wasm64 |
| AOT x64 or AArch64 with `--wasm-memory64` | Sparse | `--portable` keeps 64-bit pointers and uses a pool of memories |

Pooled stacks space their ranges apart, so the memory reaches the last range in
use even when little of it is touched. Use `--portable` where a host limits the
size of a memory or copies it to grow, such as some browsers on phones.

Sparse stacks reserve space for each stack in one large address range.
Use them on native hosts with room for that reservation. The default is
64 MiB per stack. Adjust it with `--wasm-stack-reserve 128M`. Sparse mode
can raise the declared memory maximum beyond the requested page budget or
the engine limit. Keep the pooled default for V8.

Use `--wasm-fixed-regions` for older engines or existing memory layouts.
Profiling, region statistics, worker arrays and very small page budgets
can select this layout automatically. See [layout details and limits](TARGET.md#pooled-multi-memory-data-stacks).

## Fast iteration on large projects (`--jobs`, `--cache-dir`, `--wasm-memory64`)

When invoking `goosew` directly on multi-file codebases:

```sh
# Incremental typecheck & Direct Wasm64 dev build (deterministic across thread counts)
goosew src/main.goose --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 \
  --cache-dir build/goose-cache --jobs auto -O0 -o build/app.wasm
```

- Use **`--jobs N`** (`-j N`) to bound compiler concurrency. `--jobs auto` uses up to 16 logical CPUs. Native workers take the next available import as they finish parsing. The compiler assigns final source and node IDs in serial import order. Two thread pools allow lifetime checking and code generation to overlap on large inputs.
- On Linux x86-64 with glibc, the default single-unit source build of `goosew` requests transparent huge pages for its own data regions. This can speed up large compiles and increase peak memory. Set **`GOOSEW_HUGE_PAGES=0`** before starting the compiler or daemon to use the original allocation policy. The compiler checks visible cgroup v2 memory limits at the first default region allocation and skips the optimization below 1 GiB. Generated programs keep their existing runtime. [Measurements and limitations](../bench/results/2026-12-17/compiler-pages/README.md)
- For split **`--target c --run`** builds on Unix, the driver skips cached objects and starts up to the job limit of C compiler processes. When there are more files than workers, it assigns larger files first and balances the estimated bytes per worker. Linking follows the original manifest order after all workers succeed.
- For multiple independent builds with the portable Wasm64 compiler, [Node’s `--batch` option](TARGET.md#building-several-programs-on-v8) shares compiled code across fresh compiler instances.
- **`--watch` & `--daemon` (`--daemon-status`, `--daemon-stop`, `GOOSEW_DAEMON=1|0`):** `--watch` builds again whenever a file of the program changes. gosling starts anew each time and needs no daemon, so it ignores `--daemon`. With `--compiler classic` they keep a persistent compiler session in memory (or behind a per-user `AF_UNIX` socket for ordinary one-shot CLI commands) with directory `inotify`, O(edited-fn) in-place frontend patching, Tier-1 incremental lifetimes, bit-exact `-O0` Wasm hot-splice (`1.7–6.3 ms` on `selfhost`, `3.3–11.2 ms` on `squid-lang`), and resident `-O1`/`-O2` / `--check` cloned-snapshot re-optimization (`~94 ms` warm `-O2` edit / `~1.9 ms` unchanged repeat on `selfhost`). Hosted `--watch` keeps its default cache in memory. On hosts without file notifications it polls more often just after a build, then backs off to 100 ms.
- **`--c-split-dir DIR` & `--c-units N`:** Emits content-addressed split C translation units with stable symbol/bucket hashing so unchanged units hit `<cache-dir>/c-obj/<sha256>.o` across edits (and links with `lld` when available).
- **`--cache-dir DIR`:** Content-addressed build cache (`selfhost/cache.goose`) with two layers:
  - **Whole-build cache:** SHA-256 keys compiler binary identity, target/opt/flags, entry + transitive imports, `embed_file`/`embed_shader` payloads, and shadowing probes — returning unchanged `--check` or `.wasm`/`.c` outputs in tens of milliseconds.
  - **Incremental lifetime certificates (`l_<fp>.life`):** On edited-file rebuilds whose canonical lifetime skeleton is unchanged (comments, formatting, literal values, pure scalar `let`/`var`/`if` body logic, inert helpers), `goosew` reuses the validated lifetime certificate instead of re-running the full lifetime fixed point, while automatically re-analyzing whenever reference flow, borrowing, mutation, or control flow changes.
- **`--wasm-memory64` & `--wasm-max-pages N`:** Targets 64-bit WebAssembly linear memory so large self-hosted programs and compilers can reserve gigabytes of virtual address space without exhausting wasm32's 4 GiB cap. gosling divides the allowed memory among all arrays that grow, so a limit that the program nearly fills can be too low. It takes `65536`, and any smaller number together with `--wasm-sparse-stacks`, as up to 16 GiB for `wasm-direct`, the most that V8 gives a module, and as no limit for the `aot` targets. Other numbers up to 262144 hold, and above that up to four times as much is reserved. There, `--wasm-stack-reserve SIZE` also sets the most that one array gets, for the `aot` targets and `wtime-aot`.
- `--wasm-outline` shares code for opening fresh, empty growable arrays, appending literal bytes to ordinary growable arrays and adding memory pages. It can also keep up to 16 fields of a local record in Wasm locals and skip unused code for updating other array headers. Region limits and runtime checks still apply. On a large program, measure both Wasm translation time and the cost of the extra calls before enabling it. This option is off by default.
- **`--compiler gosling|classic|gosling-only` (also `GOOSEW_COMPILER`):** What makes the Wasm and the C. The default, [gosling](../gosling/README.md), is built from scratch and 2 to 6 times as fast as `classic`, the older compiler. Programs run about as fast with either. gosling has one level of optimization, so `-O0` to `-O2` change nothing there. `classic` steps in for the few options that gosling doesn't take, such as `--c-split-dir`. It doesn't with `gosling-only`. gosling refuses some programs that `classic` takes and the other way around: see [what it does otherwise](../gosling/README.md#what-it-does-otherwise). `--wasm-stats` says which of them made a module. With C the two can't be mixed in one program: the runtime of `--emit-runtime` belongs to the compiler that wrote it.
- `--wasm-names` writes a Wasm name section with the Goose function names. It changes no code. Use it with `wtime-aot --function-map` to profile a native program.
- `--wasm-word-views` lets one global `u32[>..]` array hold values of many types. If `words` is such an array, a global growable array named `Point_in_words` holds nothing itself: `Point_in_words[i]` is the `Point` that starts at word `i` of `words`. A program with its own allocator in `words` can so keep every value at a 32-bit position. Views can only be indexed, and the checks compare the index with the length of `words`, not with the end of the value, so leave room there. Values may contain references only to what lives longer than `words`. New elements that `resize(n, 0)` adds to `words` cost nothing, so never shrink it. The global `u8[>..]` array that the program indexes most gets a place in memory that instructions reach in fewer bytes. The option needs `-O2`, `--wasm-memory64`, `--wasm-sparse-stacks` and a `--wasm-stack-reserve` of at least 256M, and does not support threads.
- `--unsafe-no-index-checks` omits the bounds checks of index and slice expressions in direct Wasm. An index out of range then reads or writes other memory instead of failing. Growth, null, arithmetic and stack checks remain. Use it only for programs whose tests pass without it.
- **`--library` & `--reachable-program`:** Compile library modules without a `main` function (checking only exported entrypoints and reachable code).
- **`--error-format text|json`, `--color auto|always|never`, `--wasm-stats FILE`:** Structured diagnostics and per-stage compile/cache timing telemetry (`parse_ns`, `typecheck_ns`, `lifetime_ns`, `optimize_ns`, `backend_ns`, `cache_hit`, `life_cache_hit`).
- **`goosew guide [topic|--cheatsheet|--list]`:** Prints a built-in, version-matched Goose `v2026.6` language (`coro fn`, `linear`, `trusted fn`, `const assert`, etc.) & `goosew` CLI cheatsheet (or one focused topic: `rules`, `types`, `structs`, `refs`, `control`, `stdlib`, `cli`, `idioms`) directly from both the native and portable Wasm compiler binaries.

## Optional Wasmtime & `wtime` hosts

### Native Rust Wasmtime host (recommended for Wasm64 & fast cold JIT)

With Rust 1.97 or newer, build [`host/rust`](../host/rust/README.md):

```sh
cargo build --locked --release --manifest-path host/rust/Cargo.toml
host/rust/target/release/goose-wasmtime --fast-jit build/app.wasm \
  --cache build/app.cwasm -- arg1 arg2
```

- **`--fast-jit`** enables Wasmtime 50.0.1's **Winch** baseline compiler (`Strategy::Winch`, ~2× faster cold JIT than Cranelift `OptLevel::None` and ~4–5× faster than `OptLevel::Speed` on large `-O0` modules), automatically falling back to Cranelift `OptLevel::None + SinglePass` for modules that use proposals Winch does not yet support (`wasm_exceptions`, `wasm_tail_call`, `wasm_gc`, etc.).
- **`--cache PATH`** persists the compiled `.cwasm` beside a mode-specific `.sha256` stamp (`winch-fast-jit:`, `cranelift-fast-jit:`, or bare digest for `OptLevel::Speed`).
- **`--entry NAME`** invokes an exported function after `_start` (for `--library` modules such as `squid-lang`'s `squid_goose_main`).

### Zero-Clang native compilation & `wtime` (`--target aot-x64|aot-aarch64`, `--runner`)

Goose's direct Wasm pipeline pairs directly with [`wtime`](https://github.com/mewhhaha/wtime) (Goose Edition) to produce static zero-`libc`, zero-Clang Linux executables (including Wasm64 programs and the self-hosted `goosew` compiler itself) via `wtime-aot`, or to run Wasm modules via `wtime-goose`:

```sh
# Emit a standalone Linux x86-64 or AArch64 static ELF directly from Goose (zero Clang/LLVM)
goosew examples/life.goose --target aot-x64 -O2 -o build/life --run
goosew examples/life.goose --target aot-x64 -O0 -o build/life-fast --run  # uses wtime-aot --baseline
goosew examples/life.goose --target aot-aarch64 -O2 -o build/life-arm64

# Choose a specific Wasm runner with --run
goosew examples/life.goose -O2 --run --runner winch
goosew examples/life.goose -O2 --run --runner wtime-aot
goosew examples/life.goose -O2 --run --runner wtime-aot-fast
goosew examples/life.goose -O2 --run --runner wtime
```

Set `WTIME_AOT_BIN` or place `wtime-aot` on `PATH` (or beside `goosew`) to select the `wtime-aot` executable, and `WTIME_GOOSE_BIN` or `wtime-goose` on `PATH` for `--runner wtime`.

### Legacy C++ Wasmtime host

- To build the legacy C++ Wasmtime host instead:

```sh
python scripts/build_wasmtime_host.py
build/bin/goose-wasmtime build/squares.wasm
```

See [host notes](../bench/wasmtime-host.md) for the legacy C++ host configuration and historical measurements.

## Multi-instance Direct Wasm multithreading

Programs using upstream Goose concurrency (`thread_fn`, `thread_spawn`, `thread_spawn_contained`, `thread_wait`, `qput`, `qget`, `qpoll`, `qlimit`, `hardware_threads`) compile once to a standard `.wasm` module (`wasm32` or `--wasm-memory64`) with no Wasm Threads flag required. Every worker executes in its own fresh Wasm instance and private linear memory, and the host chooses concurrency at run time:

```sh
goosew jobs.goose -O2 -o build/jobs.wasm

# Native Rust Wasmtime host (supports --threads N or GOOSE_THREADS=N)
host/rust/target/release/goose-wasmtime --threads 4 build/jobs.wasm

# Node worker_threads host (uses SharedArrayBuffer queue transport automatically)
node scripts/run_wasm.mjs --threads 4 build/jobs.wasm
GOOSE_SHARED_QUEUE=0 node scripts/run_wasm.mjs --threads 4 build/jobs.wasm   # force zero-copy transferable RPC fallback
```

In the browser ([`host/web/README.md`](../host/web/README.md)), `runGoose(source, { threads: 4 })` runs workers via Web Workers + WebAssembly JSPI, automatically enabling the `SharedArrayBuffer` queue transport on cross-origin-isolated (COOP/COEP) pages and falling back cleanly to bidirectional zero-copy `ArrayBuffer` transferable `postMessage` RPC on non-COOP/COEP pages (or when `{ sharedQueue: false }` is passed).

## Contracts and scope

See [running the contracts](../tests/README.md) for the test commands and [upstream compatibility](FEATURES.md) for supported features and open gaps.
