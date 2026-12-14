# wtime AOT after the two x64 compiler changes

The runner and in-process library now use [`21fc8ba`](https://github.com/mewhhaha/wtime/commit/21fc8ba65be8f953cdace7b0bdcf545c9b168df7), including [shared register coalescing data](https://github.com/mewhhaha/wtime/pull/2) and [earlier termination of SSA pruning](https://github.com/mewhhaha/wtime/pull/3). The crates report version 0.13.0. Use the commit to include both changes. The previous pin was v0.12.0 at `2dc65a8183da132842d2317e9bb56d0d79fca216`.

**The new engine saved about 1.7% of user instructions in both directions.** Time spent on CPU fell, but the elapsed time measurements do not establish a speedup from the pin alone. The following comparisons use medians of percentage changes within pairs. Negative values mean less work or time.

| Change to wtime only | Pairs | Instructions | CPU time | Elapsed | Faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Native compiler emitting x64](merged.json) | 6 | −1.67% | −1.74% | +1.13% | 2/6 |
| [Portable compiler emitting Wasm64](hosts.json) | 5 | −1.71% | −2.04% | −0.24% | 3/5 |
| [Portable compiler, three runners in rotation](three.json) | 6 | −1.72% | −3.22% | −0.13% | 3/6 |

For native builds we held the [one-shot worker](../aot-oneshot/README.md) executable fixed and changed only its library. Both libraries ran under heavy load, with median background work of 13.43 and 13.47 logical CPUs. An [intermediate test](probe.json) with only the first change at `13bcd61b48630a50f55a99d7224a98af40662794` saved 0.66% of instructions. Background work varied between experiments.

## Building a native executable

The [eight matched pairs](comparison.json) compare the complete standard and optional compilers on the **same new engine**. Both used eight jobs and the in-process library. The [worker](../../../../selfhost/aot-jobs/README.md) runs emission alongside lifetime checks and skips retaining functions after a single build. All eight traces confirm use of the worker. The [separate single-build experiment](../aot-oneshot/README.md) measures the incremental benefit of skipping cache publication.

| Full process | Standard | Goose worker | Median paired change |
| --- | ---: | ---: | ---: |
| Elapsed | 1.685 s | 1.279 s | −24.04% |
| CPU across threads | 5.837 s | 5.584 s | −4.46% |
| User instructions | 40.74 billion | 39.22 billion | −3.73% |

Elapsed time ranged from 1.598 to 1.756 s for standard and 1.253 to 1.366 s for the worker. The [harness](../aot-jobs/matched.py) alternated the order and accepted all eight pairs. The precheck allowed 13 busy CPUs. Other work occupied at most 12 logical CPUs per timed build, with at most one CPU difference per pair. Its medians were 9.14 and 9.02. An earlier [comparison](first-stage.json) and [checks](first-checks.json) used the first bootstrap generation. We repeated both with the verified fixed-point build for the table and chart.

## Running the portable compiler

The same Wasm64 compiler ran with two jobs and eight host threads. Each run started a new host process. We measured [startup](startup.json) with two `--help` invocations per runner and [complete builds](three.json) with six per runner. The complete builds include startup.

| Median user instructions | v0.12.0 | 21fc8ba | 21fc8ba with ShortRun |
| --- | ---: | ---: | ---: |
| Startup | 34.92 billion | 33.97 billion | 25.88 billion |
| Complete build | 55.48 billion | 54.52 billion | 46.85 billion |

ShortRun skips some optimizations. It used 23.8% fewer instructions at startup and 14.1% fewer in a complete build than the regular runner at the new pin. In the three-way trial, paired CPU time fell 12.93% and elapsed time rose 10.09%. We also ran just these two runners in alternating order.

| ShortRun vs regular | CPU time | Elapsed | Faster | Median busy CPUs elsewhere, regular / ShortRun |
| --- | ---: | ---: | ---: | ---: |
| [Affinity restricted to CPUs 0–3](four.json) | −10.61% | +34.42% | 1/6 | 13.75 / 14.17 |
| [All 16 logical CPUs available](adjacent.json) | −13.06% | +4.88% | 1/6 | 9.75 / 10.26 |

Both sets ran on shared CPUs. The background measure covers the whole machine, even in the restricted case. Scheduling under that load can dominate elapsed time. Keep the regular runner as the default. The [ShortRun build](../../../../host/wtime-aot/README.md) remains available for experiments.

## Correctness

The [final worker](current-checks.json) and the [fixed driver used to isolate the library change](merged-checks.json) each matched 11 cases and the self-build. The [regular](hostcheck.json) and [ShortRun](coldcheck.json) hosts matched on diagnostics and output. Every timed native build produced the same ELF, and every portable build produced the same 9,892,635-byte Wasm64 module. The harnesses check SHA-256 after timing.

The [cache upgrade](upgrade.json) used a shared directory for the old and new builds. The prepared host image changed stamps, the executable cache retained the old entry and added one new key, and the next invocation reused both new files. The [ordinary in-process session](merged-session.log) reused all 2,941 functions on a second compile.

[Qualification](qualification.json) compared the working tree against `3d9bbe33200fe84a364ef75335390a3e896a91fa`. The unprofiled compiler reached a fixed point. All 10,721 comparisons matched, all 54 native checks passed, and default and memory64 conformance had zero unexpected failures. The unit suite ran 247 tests with one skip. The report omits command lines and local log paths.

## Reproduction

Use Linux x86-64 with permission to count user instructions. We used a Ryzen 7 7800X3D, Python 3.14.10, Clang 23.1.5, Rust 1.99.1 and Node 26.13.1. See [binary digests](tools.json). Timed builds used fresh processes without a daemon, profile, precompiled machine code or output cache. All compiled the same sources at `-O2`.

Start at the repository root at this change. Set `GW` to the [unprofiled builder at 2d16f91](../aot-overlap/README.md#reproduce) and `WT` to a wtime checkout containing `21fc8ba`. Use absolute paths. The old runner and library use the previous pin. The portable guest is the [same frozen compiler](../wtime-refresh/README.md#reproduction) as in the earlier engine comparison.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
X=$(mktemp -d)
P="$PWD/bench/results/2026-12-12/wtime-013"
mkdir -p "$X"/{old,new,frozen,guest,start,pin}
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' native stdlib |
  tar xf - -C "$X/frozen"
git archive 3d9bbe3 host selfhost native stdlib scripts bootstrap | tar xf - -C "$X/old"
git archive 2d16f91 host selfhost native stdlib | tar xf - -C "$X/guest"
python3 -B "$X/guest/selfhost/wasm-jobs/build.py" --compiler "$GW" -o "$X/worker.wasm"

build_tools() {
    local src=$1 dest=$2
    python3 -B "$src/scripts/bootstrap.py" --verify --build-dir "$dest/build"
    cp "$dest/build/bin/goosew" "$dest/goosew"
    for package in wtime-aot wtime-aot-ffi; do
        cargo build --locked --release --manifest-path "$src/host/$package/Cargo.toml" --target-dir "$dest/target"
    done
    cp "$dest/target/release/goose-wtime-aot" "$dest/runner"
    cp "$dest/target/release/libgoose_wtime_aot.so" "$dest/"
}
build_tools "$X/old" "$X/old"
build_tools "$PWD" "$X/new"
python3 -B host/wtime-aot/cold/build.py --check --wtime "$WT" -o "$X/new/cold"
python3 -B "$P/upgrade.py" "$X/old" "$X/new" "$X/upgrade.json"

python3 -B "$X/old/selfhost/aot-jobs/build.py" --compiler "$GW" -o "$X/pin/stock"
python3 -B selfhost/aot-jobs/build.py --compiler "$GW" -o "$X/thread"
mkdir "$X/pin/lab"
cp "$X/pin/stock/goosew-aot-jobs" "$X/pin/lab/"
cp "$X/thread/libgoose_wtime_aot.so" "$X/pin/lab/"
ln -s "$X/frozen" "$X/pin/frozen"
python3 -B "$P/../aot-oneshot/paired.py" "$X/pin" "$X/merged.json" 6
cp "$X/new/goosew" "$X/stock"
cp "$X/new/libgoose_wtime_aot.so" "$X/stock.so"
python3 -B "$P/../aot-jobs/matched.py" "$X" "$X/comparison.json"
python3 -B selfhost/aot-jobs/check.py "$X/stock" "$X/stock.so" "$X/thread/goosew-aot-jobs" "$X/checks.json" --source "$X/frozen"

M="$P/../wtime-refresh/measure.py"
python3 -B "$M" "$X" "$X/hosts.json" 5 host-old host-new
python3 -B "$M" "$X" "$X/three.json" 6 host-old host-new host-cold
taskset -c 0-3 python3 -B "$M" "$X" "$X/four.json" 6 host-new host-cold
python3 -B "$M" "$X" "$X/adjacent.json" 6 host-new host-cold
cp "$X/worker.wasm" "$X/start/"
cp "$X/old/runner" "$X/start/old"
cp "$X/new/runner" "$X/start/current"
cp "$X/new/cold" "$X/start/cold"
python3 -B "$P/../aot-startup/startup.py" "$X/start" > "$X/startup.json"
for host in runner cold; do
    python3 -B "$P/../aot-startup/check.py" "$GW" "$X/new/$host" "$X/worker.wasm" "$X/$host.json"
done
```
