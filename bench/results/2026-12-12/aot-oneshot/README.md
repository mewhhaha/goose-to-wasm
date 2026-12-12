# Avoid retaining compiled functions after a single build

The [optional Linux x64 worker](../../../../selfhost/aot-jobs/README.md) finished the compiler rebuild sooner in **7 of 8 load-matched pairs**. The median within-pair reduction was **1.8% in elapsed time** and **2.3% in peak resident memory**. All executable bytes matched. This measures a native compiler emitting a standalone executable through wtime, with no change to how the resulting program runs.

## Why this helps

The driver launches the emitter only for a single uncached build. Its old library called `WtimeAotSession::compile_x64`. Even with no disk cache, wtime kept compiled code, relocation records and a validation index for the next invocation in that session. The process exited without using any of them.

The [worker wrapper](../../../../selfhost/aot-jobs/ffi.patch) now calls `compile_wasm_to_x64_so` with the same standalone target, native ISA, job count and optimization settings. That entry point goes through full validation, optimization and linking without creating a session cache. It returns an image to the parent, which still checks lifetimes, diagnostics and the destination before publishing. The ordinary export keeps the session for repeated builds and explicit caches.

## Self-build measurements

The times below are separate medians. Changes are medians of the percentage change within each pair. A negative number means less time, work or memory. Other work occupied a median of 6.54 logical CPUs during the control and 6.70 during the candidate in the matched comparison.

| [Load-matched builds](matched.json) | Previous worker | One-shot worker | Paired change |
| --- | ---: | ---: | ---: |
| Full process | 1.203 s | 1.195 s | −1.78% |
| CPU across threads | 5.522 s | 5.518 s | −0.30% |
| User instructions | 39.972 billion | 39.883 billion | −0.22% |
| Peak RSS | 1,116 MiB | 1,087 MiB | −2.31% |
| wtime link phase | 15.73 ms | 6.87 ms | −52.37% |

Link time, instructions and peak RSS fell in all eight matched pairs. The link timer includes the old session publication work. The separate [first run](first.json) had no load filter. The new path won 6/8 pairs with 2.10% lower median paired time and 2.13% lower peak RSS. The full-build time saving is small compared with normal timing variation. Most native compilation time still goes to SSA optimization and register allocation.

The [load filter](matched.py) allowed 90 seconds to collect eight pairs. The precheck required at most 13 busy CPUs over one second. Each pair needed at most 12 other busy CPUs per build and at most one CPU difference. The report retains the one excluded pair. We alternated order on accepted pairs. Both runs measured fresh processes including startup, file reads and output writes. The [harness](paired.py) verifies the ELF digest outside the timer. No profile, daemon, prior machine code or compiler output cache was used.

## Correctness

The [worker checks](checks.json) cover 11 cases including rejected programs, worker failure, output collisions, forced scheduling and ordinary compilation. The generated compiler reproduced the same 9,892,635-byte Wasm64 image as the native compiler. In a separate [resident session check](session.log), the ordinary library entry point reused all 2,941 functions on the second compile and produced identical bytes. That check was outside the timed builds.

The [standard compiler checks](qualification.json) reached a fixed point with zero differences in 10,721 comparisons and no unexpected contract failures. The initial unit suite lacked a checkout-local Python and used Node 24 without JSPI. All affected cases passed after linking the project environment and selecting Node 26.13.1.

## Reproduce

Use the [unprofiled native bootstrap compiler](../aot-overlap/README.md#reproduce) as `GW`. The control and candidate use the same driver binary and wtime `2dc65a8183da132842d2317e9bb56d0d79fca216`. We used Clang 23.1.5, Rust 1.99.1, Python 3.14.10 and Linux x86-64 on a Ryzen 7 7800X3D. Linux user instruction counters must be accessible. The reference hash depends on the native instruction set.

Run from the root of the commit that introduced this experiment. The base is `acf4d2d27f271a236cecf43af50977c4ce1559e0`. The worker library is the only changing binary, so we used one copy of the previous driver for both runs.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
X="$(mktemp -d)"
P=bench/results/2026-12-12/aot-oneshot
mkdir "$X/base" "$X/frozen"
git archive acf4d2d selfhost native stdlib host/wtime-aot-ffi | tar xf - -C "$X/base"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' native stdlib |
  tar xf - -C "$X/frozen"
python3 -B "$X/base/selfhost/aot-jobs/build.py" --compiler "$GW" -o "$X/stock"
python3 -B selfhost/aot-jobs/build.py --compiler "$GW" -o "$X/lab"
cmp "$X/stock/goosew-aot-jobs" "$X/lab/goosew-aot-jobs"
python3 -B "$P/paired.py" "$X" "$X/first.json" 8
python3 -B "$P/matched.py" "$X" "$X/matched.json"
cargo build --manifest-path host/wtime-aot-ffi/Cargo.toml --release --locked
python3 -B selfhost/aot-jobs/check.py "$GW" \
  host/wtime-aot-ffi/target/release/libgoose_wtime_aot.so \
  "$X/lab/goosew-aot-jobs" "$X/checks.json" --source "$X/frozen"
(cd "$X/frozen" && "$GW" selfhost/main.goose --stdlib stdlib --wasm-memory64 \
  --wasm-max-pages 4194304 -O2 --jobs 1 -o "$X/serial.wasm")
python3 -B "$P/session.py" "$X/lab/libgoose_wtime_aot.so" "$X/serial.wasm" \
  7651dd93a2895569d333fc581d4c7bb97331b05ac5e55c6b8ad33b6a09bcc9aa
```
