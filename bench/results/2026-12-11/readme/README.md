# Compiler and runtime measurements, December 11, 2026

[Charts](../../../RESULTS.md) · [Full builds](comparison.json) · [Example programs](examples.json) · [Hosted builds](hosted.json) · [8 and 32 builds](batch-release.json) · [64 builds](batch-debug.json)

We ran each suite separately on Linux x86-64, Ryzen 7 7800X3D, eight cores and 16 hardware threads. Other builds were active. The one-minute load average at the start of each full-build round ranged from 21.9 to 33.2. The example suite started at 26.0 and ended at 18.9. Small differences can change direction under load. Compare configurations within a suite.

The checkout was `f3da783a17f6dc3bf23295c30789143c09222f2d`. The compiler, runtime, hosts and standard library match `0eed9a5485db7a77426656537a6be75a01aea4b2`. The native compiler was a verified unprofiled Clang 23.1.5 build, SHA-256 `6245300bc079e73595d896f7cb11b6731a1e80f84ebabf828b3a1cd062d18b33`. All suites disabled the daemon. The OS file cache stayed warm.

## One full build

[Six rounds](comparison.json) rotated the ten configurations, reversing each adjacent pair of rounds. Each trial started a new process and wrote a fresh Wasm64 module from the full frozen compiler tree at `-O2`. All 60 results matched the 9,889,200-byte native reference byte for byte. The precompiled control alone reused engine code after an untimed warmup.

| Compiler | Median wall time | Range |
| --- | ---: | ---: |
| Native, one job | 1.727 s | 1.27–2.03 s |
| Native, eight jobs | 1.512 s | 1.31–1.73 s |
| Wasm64 on wtime-aot, cold | 3.863 s | 3.67–4.45 s |
| Wasm64 on wtime-aot, precompiled | 3.280 s | 2.78–3.94 s |

The six additional configurations use the [private worker experiment](../private-mappings/README.md), Rust 1.99.1 and wtime `58fac262e258579772f3b4535919c4a6e9f5e458`. Eight mapped workers with serial checks took 3.265 s at the median. They finished first against the cold standard runner in five of six rounds. The median of within-round speedup ratios was 1.15×. Results varied across runs, so these data do not establish a general speedup.

At four workers, copying took 3.552 s and mapping took 3.560 s. Their respective median worker setup times were 133.5 ms and 2.75 ms. The memory figures come from one additional build per configuration, sampling Linux proportional set size about every 20 ms. Copying peaked at 1,751 MiB and mapping at 1,062 MiB. The sampler can miss short peaks. The raw timing fields are seconds unless labeled otherwise.

## Examples and runtime

The [example harness](examples.py) runs the [December 7 protocol](../../2026-12-07/v2026.5-benchmarks/measure_dev_and_runtime.py) with upstream Goose **v2026.6** and its matching standard library. The wrapper replaces the version in the original result keys and records the actual date. The [JSON](examples.json) identifies the tools by digest, including the separate standalone wtime-aot x64 tool. Wasmtime used Python bindings 50.0.1.

Five rounds alternate order on logical CPU 7. We warm the upstream build cache and compile the Goose C runtime objects before timing builds. The x64 build includes both Wasm emission and a separate wtime-aot invocation. Across eight programs the medians of per-program medians were **7.75 ms** for Direct Wasm, **17.99 ms** for x64 through wtime-aot, **229.40 ms** for goosew plus Clang and **124.98 ms** for upstream Goose plus Clang.

The suite checks the resulting executables against the examples’ expected output. It then measures five programs as native processes and as prepared modules in Wasmtime, checking each execution. The Mandelbrot case measures the kernel's own timer at 2048 × 2048 with a 1,000-iteration limit and verifies checksum `1038538536`.

## Portable compiler

All three hosts use one `-O2` Wasm64 compiler with a 65,536-page limit. [Single builds](hosted.json) time guest execution for two wasm32 outputs at `-O0`. Each host runs six times per program in rotating order with fresh instances. The wtime-aot engine cache is primed. Every output digest must match the native compiler.

The [batch harness](../compiler-front-end/batch.py) uses Node 26.13.1. It compares separate launches against a single `--batch` process, including startup, file I/O and shutdown. It checks all outputs and diagnostics against the native reference. The examples and standard library frozen at `3be78b8` match this checkout. The [first run](batch-release.json) builds eight examples at `-O0` and then 32 configurations across two memory widths and two optimization levels. The [second run](batch-debug.json) adds debug variants for 64 builds. Each size uses three rounds with alternating order. Machine load changed between sizes.

## Reproduce

Use the repository root on Linux with Python 3.12 or later and the tools identified above. Start with a fresh build directory. Set `UPSTREAM` to the unpacked upstream v2026.6 Linux archive and `WTIME_AOT_BIN` to the standalone x64 compiler. Install the project’s Python requirements. The [private worker setup](../private-mappings/README.md#reproduce) describes the pinned Rust dependencies.

```sh
export GOOSEW_DAEMON=0
dir=bench/results/2026-12-11
cc=build/bin/goosew
python3 scripts/bootstrap.py --verify
python3 "$dir/private-mappings/build.py" "$cc"
python3 "$dir/private-mappings/check.py"
python3 "$dir/readme/run.py" "$cc"
python3 "$dir/readme/examples.py" "$cc" "$UPSTREAM" "$WTIME_AOT_BIN"

module=build/compiler.wasm
"$cc" selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 65536 -O2 -o "$module"
python3 "$dir/compiler-front-end/batch.py" --before "$cc" --module "$module" \
  --node "$(command -v node)" --output build/batch-release.json
python3 "$dir/compiler-front-end/batch.py" --before "$cc" --module "$module" \
  --node "$(command -v node)" --output build/batch-debug.json --include-debug
cargo build --release --locked --manifest-path host/wtime/Cargo.toml
python3 "$dir/readme/hosted.py" "$cc" "$module" host/wtime/target/release/goose-wtime \
  build/private-mappings/frozen/host/wtime-aot/target/release/goose-wtime-aot
```

The scripts write to `build/`, with the full build comparison in `build/private-mappings/comparison.json`. The [chart generator](../../../readme_charts.py) reads the archived copies here.
