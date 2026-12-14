# Build a native executable while checking lifetimes

This optional native compiler uses a Goose `thread_fn` to generate Wasm and compile it through wtime while the parent checks lifetimes. It keeps both stages in one process. It needs no `fork`, Linux task enumeration, shared Wasm memory or changes to the wtime repository. Only the Linux x86-64 host and Linux x64 executable target have been tested. The release compiler and normal bootstrap are unchanged.

## Try it

Start in the repository root with a native `goosew`, Python 3, GNU patch, Clang and the Rust toolchain pinned in `host/wtime-aot-ffi`. The build places a separate executable and its matching library together in `build/aot-jobs`. Keep both files together.

```sh
python3 -B selfhost/aot-jobs/build.py --compiler build/bin/goosew
mkdir -p build/aot-jobs/out
env -u WTIME_AOT_BIN -u GOOSEW_WTIME_AOT_LIB GOOSEW_DAEMON=0 GOOSEW_JOB_TRACE=1 \
  build/aot-jobs/goosew-aot-jobs selfhost/main.goose --stdlib stdlib \
  --wasm-memory64 --wasm-max-pages 4194304 --target aot-x64 -O2 --jobs 8 \
  -o build/aot-jobs/out/compiler
```

Look for `job used` on stderr. Remove `GOOSEW_JOB_TRACE` for normal diagnostics. The `send`, `checked` and `used` timestamps count nanoseconds since the split. The `optimize`, `wasm` and `aot` durations are worker time. They overlap the parent and cannot be added to the total.

- Both explicit and automatic job counts require at least four jobs and 32,768 parsed nodes to try the worker. If the checker finishes lifetime analysis on its fast path, the driver continues without copying the compiler tables. The ordinary path can still use all requested jobs for the parallel stages. Use `--jobs 1` for serial compilation.
- To exercise worker launch on small or value-only inputs, set `GOOSEW_AOT_WORKER=force` with `--jobs 8`. This diagnostic override bypasses only those two scheduling decisions. All validation and other eligibility checks still apply.
- The worker is for a single `-O2 --target aot-x64` build. Watch, daemon, cache, profile, debug, statistics, dependency, library and run modes use ordinary compilation. So do coroutines, checkfree promises, an older library without the new entry points, or an external CLI selected via `WTIME_AOT_BIN`.
- Use a separate output directory. The standard driver's existing collision check can miss two spellings of the same path, including an absolute output paired with a relative input.

## What changes in the build

[build.py](build.py) stages independent source trees. It builds a short-lived C generator that knows about the single emitter launch in this driver. This private generator is used only to build the optional compiler. It runs once at `-O0` to keep setup short. The resulting compiler is built at `-O2` and retains ordinary code generation for user programs. No profile or training step is involved.

1. The [driver](driver.patch) parses and type checks once. The [emitter](emission.goose) receives independent arrays of typed nodes, symbols and related tables. Links between them are indices.
2. The [private generator](generator.patch) puts array descriptors in the launch packet. The sender waits on a [condition variable](snapshot.h) until the worker has copied all 19 tables directly to its own data stacks. A contained abort also wakes the sender. The copy finishes before either side can change a table. Only this driver uses the specialized launch.
3. The parent uses one job for lifetimes and thread globals. The emitter has the remaining jobs for optimization, Wasm emission and then wtime. The native compiler pool picks up its dispatch owner's globals under the pool lock. Only one side can dispatch work to the pool at a time.
4. For this single build, the [wtime wrapper](ffi.patch) calls the standalone x64 compiler without retaining compiled functions or a validation index for another invocation. It returns an in-memory image without receiving an output path. The parent joins the emitter, checks diagnostics and output paths, and either publishes the image atomically or frees it through the [native bridge](bridge.patch). A missing lifetime proof, warning, contained failure or wtime error can require a second pass on the checked program. This preserves diagnostics at the cost of extra work on those inputs.

## Verify the build

The [worker selection measurements](../../bench/results/2026-12-12/aot-selection/README.md) compare explicit eight-job builds across four examples, three generated programs and a compiler self-build.

In a [separate comparison](../../bench/results/2026-12-12/aot-oneshot/README.md), avoiding session bookkeeping reduced paired median self-build time by 1.8% and peak RSS by 2.3%. Repeated builds through the ordinary export still use the wtime session.

An [experiment with early function batches](../../bench/results/2026-12-12/aot-stream/README.md) found no reliable speedup on the compiler self-build. This driver sends the complete Wasm module to wtime.

The differential check takes a normal native compiler, its standard wtime library and the optional compiler. It compares default and forced scheduling against the standard compiler, checks diagnostics and output publication, and runs the generated 100-function and 4,000-function programs. With `--source` it also builds a full compiler twice, compares the executables and uses the new one to rebuild the reference Wasm module. Give it a directory containing `selfhost`, `stdlib` and `native`.

```sh
cargo build --manifest-path host/wtime-aot-ffi/Cargo.toml --release --locked
python3 -B selfhost/aot-jobs/check.py build/bin/goosew \
  host/wtime-aot-ffi/target/release/libgoose_wtime_aot.so \
  build/aot-jobs/goosew-aot-jobs build/aot-jobs/checks.json --source .
```

[Self-build measurements and frozen inputs](../../bench/results/2026-12-12/aot-jobs/README.md)
