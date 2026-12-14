# Building goosew with upstream Goose and goosew

On December 12, 2026, we built the same compiler sources three ways at `-O2`. Both native paths produced a runnable Linux x64 executable. Direct Wasm64 produced a portable module. All three compilers then rebuilt the same **9,892,635-byte Wasm64 module** byte for byte.

![Speed relative to upstream Goose for a complete build of goosew](../../../charts/selfhost_speed.svg)

| Build path | Elapsed | Range | Other CPUs busy | Relative speed |
| --- | ---: | ---: | ---: | ---: |
| goosew → Direct Wasm64 | 0.979 s | 0.971–1.068 s | 9.93 | 427× |
| goosew → Wasm64 → wtime-aot x64 | 1.759 s | 1.735–1.946 s | 9.49 | 238× |
| Upstream Goose v2026.6 → Clang | 418.236 s | One run | 10.51 | 1× |

The graph divides the one upstream time by each five-build median before rounding. We matched background CPU use to the upstream run. A [separate, busier test](#matching-background-work) yielded 207× for Wasm64 and 96× for native. The ratios measure how quickly these toolchains built this compiler. They do not predict how fast the generated programs run.

## Method

The input was [`selfhost/main.goose`](../../../../selfhost/main.goose) at `aeb051c4d6aace8fea3663910425b069433c6cba`. Its top-level `selfhost/` directory contains 82,100 lines of Goose. All three builds read the same frozen sources and standard library. The vendored standard library matches the files in the upstream v2026.6 release.

Each process ran on the same Linux Ryzen 7 7800X3D machine with 16 logical CPUs. We measured wall time from process launch through a successful exit, including writing the output. The harness removed the preceding output before starting the timer and hashed the new file afterwards. The daemon was off, the compiler had no profile and no build used a compiler output cache. Filesystem caches could remain warm. As in the example suite, we built a small program first so upstream Goose could reuse its Clang runtime object.

- **Direct Wasm64** ends with a portable module. Running it requires a compatible host.
- **Native via wtime-aot** starts from the Goose sources again. `goosew` produces Wasm64 and invokes the wtime-aot v0.12.0 CLI to produce a standalone Linux x64 executable. Both stages are timed.
- **Upstream Goose** uses the v2026.6 release and Clang 23.1.5 to produce a Linux x64 executable. This is the native-to-native comparison for the wtime-aot path.

All paths use `-O2`. Each toolchain defines its own optimizations. Both `goosew` paths use eight jobs. Upstream uses its standard build command. The unprofiled `goosew` binary matches the [fixed-point bootstrap](../validation-reuse/qualification.json). The [initial run](results.json) records tool hashes, wall seconds, CPU seconds, estimated concurrent CPU use by other work, peak RSS in KiB and output hashes.

## Matching background work

The upstream reference ran once and took almost seven minutes. We then alternated the order of the two `goosew` targets for five rounds. During these short builds other work occupied a median of 15.04 logical CPUs for Direct Wasm64 and 14.48 for native, compared with 10.51 across the upstream build. Those five-run medians were 2.018 s and 4.364 s, respectively, or 207× and 96× relative to upstream.

For the chart we repeated the short builds with a [load filter](match.py) set before the repeat. A one-second sample within three busy CPUs of the reference starts a build. Over the timed interval, we subtract the compiler process tree’s CPU seconds from system busy seconds and divide by wall seconds. We keep the first five builds per target within 1.5 logical CPUs of the reference. The filter has no elapsed-time cutoff. The [repeat file](matched.json) keeps all 21 attempts, including the 11 outside that range. Its `round` field identifies successive attempts across both targets.

The filter accounts for average load. It cannot reproduce the scheduling or the mix of background tasks over a seven-minute build. The single upstream sample also gives no estimate of its run-to-run variation. For these reasons, treat the ratios as approximate and specific to this workload. The [low-contention measurements](../self-compile/README.md) used an earlier source snapshot and a different compiler build.

## Reproduction

Run from the checkout root on Linux x86-64. Set `U` to the extracted upstream Goose v2026.6 directory, `GW` to the unprofiled `goosew` executable, `AOT` to the [wtime-aot v0.12.0 Linux x64 executable](https://github.com/mewhhaha/wtime/releases/tag/v0.12.0) and `HOST` to the release build of [goose-wtime-aot](../../../../host/wtime-aot/README.md). Use absolute paths. The host is only needed for the output check.

```bash
export U
D="$PWD/bench/results/2026-12-12/selfhost-speed"
OUT=$(mktemp -d "$HOME/goose-speed.XXXXXXXX")
mkdir -p "$OUT"/{bin,src,tmp,goose-home}
git archive aeb051c 'selfhost/*.goose' stdlib native examples/squares.goose |
  tar xf - -C "$OUT/src"
cp "$GW" "$OUT/bin/goosew"
cp "$AOT" "$OUT/bin/wtime-aot"
export PATH="$OUT/bin:$PATH" WTIME_AOT_BIN="$OUT/bin/wtime-aot"
export GOOSEW_DAEMON=0 GOOSE_HOME="$OUT/goose-home" TMPDIR="$OUT/tmp"
cd "$OUT/src"
"$U/goose" build examples/squares.goose --cc clang -O2 --stdlib stdlib -o "$OUT/prime"
python3 -B "$D/measure.py" upstream 1
for i in 1 2 3 4 5; do
    modes="direct aot"
    if (( i % 2 == 0 )); then modes="aot direct"; fi
    for mode in $modes; do
        python3 -B "$D/measure.py" "$mode" "$i"
    done
done
python3 -B "$D/match.py"
```

[measure.py](measure.py) runs each timed command in a fresh process. The repeat stops after five minutes if it cannot find enough matching intervals.

## Output check

Outside the timer, run the three new compilers on the complete source tree. Use one job for this check so all three have the same guest settings. The standalone executable needs access to its input and output directory. Compare every rebuilt module with the original Direct Wasm64 output.

```bash
args=(selfhost/main.goose --stdlib stdlib -O2 --wasm-memory64 --wasm-max-pages 4194304 --jobs 1)
"$OUT/upstream" "${args[@]}" -o check-upstream.wasm
"$OUT/aot" --allow-files "$PWD" -- "${args[@]}" -o check-aot.wasm
"$HOST" --memory-limit-mib 262144 "$OUT/direct" -- "${args[@]}" -o check-direct.wasm
for mode in upstream aot direct; do
    cmp "$OUT/direct" "check-$mode.wasm"
done
```
