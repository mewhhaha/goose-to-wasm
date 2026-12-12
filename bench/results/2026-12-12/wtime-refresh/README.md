# Rebuilding goosew with wtime at 2dc65a8

## What changed

Both Rust dependencies now use [wtime 2dc65a8](https://github.com/mewhhaha/wtime/commit/2dc65a8183da132842d2317e9bb56d0d79fca216), which includes [ShortRun](https://github.com/mewhhaha/wtime/pull/1). There are two separate ways wtime enters a self-build.

- **Building a native executable** starts with a native `goosew`. It compiles the source to Wasm64 and calls the wtime library in the same process to produce a standalone Linux x64 executable. The previous library used `dd42e745` (0.9.1). Setting `WTIME_AOT_BIN` selects an external compiler instead. The [238× comparison](../selfhost-speed/README.md) used the v0.12.0 CLI.
- **Running the portable compiler** starts with `goose-wtime-aot`. It translates the Wasm compiler to machine code, runs it with two compiler jobs and writes a new Wasm64 module. The previous runner used `58fac262` (0.1.17). ShortRun remains opt-in for uncached runs. It now needs only the [host patch](../../../../host/wtime-aot/cold/host.patch).

## Time to build the compiler

The [earlier low-contention test](../self-compile/README.md) required at most 3.5 busy logical CPUs and at most 3% CPU pressure before each run. No interval qualified. Even after qualification finished, the lightest [one-second sample](background.csv) used 5.89 logical CPUs. These independently sampled system totals include any benchmarks in progress.

The [lighter check](light.json) pinned the process to CPUs 0–7, allowed up to eight background CPUs before and during the build and limited starting pressure to 6%. Only one round finished. The [load-matched test](matched.json) used all 16 logical CPUs and the same filter as the [upstream comparison](../selfhost-speed/README.md#matching-background-work). A one-second precheck had to be within three busy CPUs of 10.51. Timed runs had to be within 1.5 background CPUs. We used the first accepted build per configuration in each round and kept all excluded trials. The table shows medians of four complete matched rounds. The fifth matched round timed out while waiting for comparable load. Its two accepted trials remain in the data and are excluded from all five medians. The background column counts other logical CPUs busy during the matched builds.

| Output and path | Lighter, one run | Matched median | Matched range | Background |
| --- | ---: | ---: | ---: | ---: |
| Direct Wasm64 | 0.816 s | 1.012 s | 0.977–1.064 s | 9.70 |
| x64 via 0.9.1 library | 1.667 s | 1.927 s | 1.793–2.379 s | 10.35 |
| x64 via updated library | 1.745 s | 1.966 s | 1.757–2.368 s | 10.07 |
| x64 via updated library with LTO | 1.443 s | 1.901 s | 1.753–2.383 s | 9.84 |
| x64 via v0.12.0 CLI | 1.494 s | 1.854 s | 1.720–2.153 s | 9.90 |

Direct Wasm broke one second in some trials. No full native build did. The native ranges overlap and the amount of competing work varies even within the filter. These data do not establish an elapsed-time improvement from the pin change.

## Work per build

| Complete process | Previous pin | New pin | Change |
| --- | ---: | ---: | ---: |
| Native compiler writing x64 | 42.01 billion | 41.41 billion | −1.4% |
| Two-job Wasm compiler writing Wasm64 | 52.62 billion | 55.48 billion | +5.4% |

These medians count user instructions in the [library comparison](screen.json) and [runner comparison](hosts.json). Running the Wasm compiler with ShortRun took 47.79 billion instructions, 13.9% fewer than the new standard runner. ShortRun spends less time optimizing the compiler before starting it.

## Workload

The [harness](measure.py) times a fresh process from launch to exit, including reading the sources and writing the complete output. It removes the preceding output before timing. Each build uses the 82,100-line compiler at `aeb051c`, its standard library, `-O2`, Memory64 and a 4,194,304-page limit. Native builds use eight jobs. The optional Wasm compiler uses two jobs and eight host threads. Every two-job build must report an active worker.

All comparisons run on the same Linux Ryzen 7 7800X3D. We held the unprofiled native compiler and the two-job Wasm image fixed to isolate the engine. We used no daemon, training profile, compiler output cache or stored machine code. Filesystem caches could remain warm. Runs rotate the first configuration and reverse order in adjacent rounds. CPU time is summed across threads. User instructions count the whole process tree on Linux x86-64. The raw files include tool hashes, wall and CPU seconds, estimated concurrent CPU use by other work, peak RSS in KiB and output hashes.

The [December 8 native result of 1.191 s](../../2026-12-08/compile-speed-campaign/README.md#3b-zero-clang-wtime-aot-standalone-static-elfs) used the same older library but a different compiler, 75,237 lines of source and an empty cache directory. The [0.565 s result](../self-compile/README.md) stopped after producing Wasm64. Neither gives the cost of changing the wtime revision on today's input.

## Controls

The [two-round screen](screen.json), [link-time optimization trials](compare.json) and [runner trials](hosts.json) used all 16 logical CPUs under heavy load. Use these for instruction counts only.

- Bypassing the reusable wtime session saved about 0.2% of full-build instructions. The session also serves repeated builds.
- Applying ShortRun to standalone x64 emission saved about 15.8% but changed the executable and skipped optimizations for long-running programs. The [prototype](variants.patch) stays separate. Both experimental executables rebuilt the reference Wasm module.
- Fat link-time optimization with one Rust code generation unit reduced the new library's full-build instruction count from 41.42 to 39.96 billion. It increased the work of building the Rust dependency. No change to panic handling was needed.

The [phase trace](trace.txt) is a separate diagnostic run. Set `WTIME_AOT_TIMINGS=1` and run the native command below with each library. Each path compiled all 2,941 functions on eight workers, with zero reuses. The biggest costs across workers were building and optimizing the intermediate representation and assigning registers. These times overlap across threads. They cannot be added to wall time.

## Where to look next

The smallest change to test again on an idle machine is enabling fat LTO for the Rust library. It saved 3.5% of full-build instructions at the cost of a longer Rust build. Even if that translated directly to time, it would save only about 60 ms on a 1.7 s build. We kept the normal Cargo profile.

A larger experiment would stream completed Wasm function bodies to wtime while Goose finishes later functions. Direct Wasm took 9.60 billion instructions and the complete native path took 41.41 billion. Overlap could hide part of the first stage, with a theoretical upper bound of that stage's entire duration. Both stages already use multiple cores. This requires a shared interface for function metadata and validation and a plan for whole-module optimization. The benefit in seconds is unmeasured.

## Verification

The harness checked every output against the reference SHA-256. With full optimization the previous and current libraries and the v0.12.0 CLI produced the same executable (`7651dd93a289…`). We also loaded the updated library with the newly bootstrapped driver, confirmed its path in the loader trace and ran the resulting executable. It rebuilt the same 9,892,635-byte Wasm module (`27b5d24d883c…`) as the native compiler and the Wasm runners.

An upgrade check compiled and ran `examples/squares.goose` using the previous and current builds against the same cache directory. The host stamp changed and the standalone cache gained a second key. Repeating the new command reused that key. All runs printed the same result. [Worker checks](checks.json) compare diagnostics and output bytes to the native compiler.

The [qualification record](qualification.json) includes the initial run and both reruns. The bootstrap reached a fixed point without a profile. All 10,721 comparisons with the previous compiler matched, and all 54 native checks passed. The two default gaps and six Memory64 gaps were expected. We restarted the default suite using the unchanged fixtures at `2d16f91` to reuse GCC builds keyed by absolute source paths. The original unit run lacked a checkout-local Python and JSPI support in Node 24.19.0. With the project Python environment and Node 26.13.1, the full suite passed with 241 passes and six skips.

## Reproduction

Use Linux x86-64 with permission to count retired user instructions. Start in the repository root. Set `GW` to the [unprofiled compiler](../validation-reuse/qualification.json) at `2d16f91` and `CLI` to the [Linux x64 v0.12.0 executable](https://github.com/mewhhaha/wtime/releases/tag/v0.12.0). Both paths should be absolute.

```bash
export GOOSEW_DAEMON=0
D="$PWD/bench/results/2026-12-12/wtime-refresh"
X=$(mktemp -d "$HOME/goose-wtime.XXXXXXXX")
mkdir -p "$X"/{old,new,lto,frozen}
git archive aeb051c 'selfhost/*.goose' native stdlib | tar xf - -C "$X/frozen"
git archive 2d16f91 host selfhost native stdlib | tar xf - -C "$X/old"
cp "$GW" "$X/goosew"
cp "$CLI" "$X/wtime-aot"
python3 -B "$X/old/selfhost/wasm-jobs/build.py" --compiler "$GW" -o "$X/worker.wasm"

build_pair() {
    local src=$1 dest=$2
    cargo +1.99.1 build --release --locked --manifest-path "$src/host/wtime-aot-ffi/Cargo.toml" --target-dir "$dest/build"
    cargo +1.99.1 build --release --locked --manifest-path "$src/host/wtime-aot/Cargo.toml" --target-dir "$dest/build"
    cp "$dest/build/release/libgoose_wtime_aot.so" "$dest/"
    cp "$dest/build/release/goose-wtime-aot" "$dest/runner"
}
build_pair "$X/old" "$X/old"
build_pair "$PWD" "$X/new"
CARGO_PROFILE_RELEASE_LTO=fat CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 build_pair "$PWD" "$X/lto"
python3 -B host/wtime-aot/cold/build.py --check -o "$X/new/cold"
python3 -B "$D/../aot-startup/check.py" "$GW" "$X/new/runner" "$X/worker.wasm" "$X/checks.json"
python3 -B "$D/measure.py" "$X" "$X/compare.json" 3 new lto
python3 -B "$D/measure.py" "$X" "$X/hosts.json" 3 host-old host-new host-lto host-cold
python3 -B "$D/measure.py" "$X" "$X/matched.json" 5 old new lto cli direct --matched
taskset -c 0-7 python3 -B "$D/measure.py" "$X" "$X/light.json" 5 old new lto cli direct --light
taskset -c 0-7 python3 -B "$D/measure.py" "$X" "$X/idle.json" 5 old new lto cli direct --idle
```

The filtered commands wait for qualifying CPU intervals. Stop a run with Ctrl+C if the machine remains busy. Every completed attempt is saved, including rejected trials.

To inspect wtime’s compilation phases, repeat this command for each library.

```bash
(cd "$X/frozen" && unset WTIME_AOT_BIN && WTIME_AOT_TIMINGS=1 \
  GOOSEW_WTIME_AOT_LIB="$X/new/libgoose_wtime_aot.so" taskset -c 0-7 "$X/goosew" \
  selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 \
  -O2 --jobs 8 --target aot-x64 -o "$X/trace.elf")
```

To repeat the two non-shipping experiments, copy the library sources to a disposable directory and apply the prototype there.

```bash
mkdir "$X/variants"
cp -r host/wtime-aot-ffi/{Cargo.lock,Cargo.toml,src} "$X/variants/"
sed -i 's/^name = "goose_wtime_aot"/name = "probe"/' "$X/variants/Cargo.toml"
patch -d "$X/variants" -p1 --fuzz=0 < "$D/variants.patch"
cargo +1.99.1 build --locked --release --manifest-path "$X/variants/Cargo.toml"
cp "$X/variants/target/release/libprobe.so" "$X/variants/"
python3 -B "$D/measure.py" "$X" "$X/screen.json" 2 direct old new single short cli
```
