# Experiments after Snapshot 97

The experiments left the published binaries unchanged. The [first local comparison](first.json) put the release source build at 274.86 ms on the Ryzen 7 7800X3D. Matching the [253.043 s upstream build](../compiler-pages/ryzen-upstream.json) would require a 21.82 ms reduction (7.94%). This is a larger gap than in the two [earlier measurements with the Snapshot 96 seed](../compiler-pages/README.md).

## Overlapping the syntax tree copy

The native compiler checks lifetimes on the main thread while another thread validates, optimizes and emits a private copy of the program. The release waits for the private copy before beginning lifetime analysis. An earlier experiment by Neon explored copying the entire context asynchronously. We tested a narrower change to the [driver and synchronization](nodes.patch). The backend captures a slice of the typed nodes and finishes copying the other tables before signaling the main thread. The frontend can append synthetic nodes and must join before writing pool checks into existing nodes. Cache-enabled builds keep the synchronous copy.

A [trace of the wait](trace-busy.log) using a [condition variable probe](observe.c) recorded 6.83 ms at the original call site and 1.71 ms at the new one across six pairs. A [second set](trace-repeat.log) measured 6.32 and 1.75 ms. The two traces saved about 5 ms at one point in a busy build. The whole build saved a median 0.56% within 12 qualifying Ryzen rounds and 0.08% and 0.91% in the two 30-round hosted series. All three intervals for the median paired saving included zero. These intervals use ordered savings 3 through 10 of 12 or 10 through 21 of 30, about 96% coverage assuming independent observations. The end-to-end result does not justify adding a synchronization requirement to the lifetime checker.

* The [experimental compiler](nodes-boot.json) reached a fixed point with its own atomic profile. Plain upstream Goose v2026.6 accepted the changed sources. The [logical fingerprints](fingerprint.txt) matched the [release source build](base-boot.json) at both pass boundaries, frame 2,000, discovery and validation. We used the [updated instrumentation](../../2026-12-12/stage-speed/fingerprints.py) because the original helper looks for an obsolete failure path.
* The [large-program checks](stress.py) exercised valid, invalid and checked array references with two workers and automatic parallelism. Four repetitions per case matched the release's output and diagnostics in the [unprofiled preview](stress.log). These checks and the timed builds are experimental evidence. Full qualification applies to the [release](../../../../selfhost/results/2026-12-17/snapshot-97/README.md).
* Instruction counts were essentially flat at [4.565 vs 4.568 billion](nodes-check.json). The copy still happens. A more substantial redesign could let the backend borrow immutable nodes and record edits separately. That would remove the large copy but require changes throughout validation, optimization and emission. Even eliminating the entire measured wait would leave most of this Ryzen gap. The cost of the new lookups is unknown.

## Clang and memory policy

Clang 23.1.5 with atomic IR instrumentation on the same training inputs reduced [instructions](ir-check.json) by 0.79%. It saved no consistent wall time. The [inlining screen](flags.json) varied the inlining threshold and optimization level. The more aggressive build changed instructions by less than 0.02%, the lower threshold increased them by about 0.08% and optimizing for size increased them by 3.70%. [Targeting the local CPU](tune.json) reduced instructions by 1.11%. Such a binary may require instructions unavailable on older CPUs. The diagnostic runs used a busy machine. They supply instruction counts only.

The [memory screen](faults.json) compared the 512 KiB prefix with [address hints](hint.c) and a 128 KiB prefix. Hints made little difference to minor faults. Starting huge pages earlier reduced minor faults from 21,266 to 9,807 but cost another 119 MiB peak RSS. The [load-filtered follow-up](pages.json) with 128 and 256 KiB admitted just one round before timeout. The [initial release comparison](fresh.json) and the [local archive comparison](package.json) admitted none. The [local CPU tuning comparison](tuned.json) admitted two of 15 attempts in 600 seconds. It tested machine function splitting with the local CPU target, alone and with the 256 KiB prefix. None of these windows provides a complete balanced comparison.

## Reproduction

Use a clean checkout of [v2026.6-8](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-8), the scripts from this directory, GNU/Linux x86-64, Clang and llvm-profdata 23.1.5. Pass an unused absolute directory outside the checkout to the [rebuild script](rebuild.sh). Atomic training can vary with worker scheduling. The raw trials identify the measured binaries by SHA-256.

```sh
export GOOSEW_DAEMON=0
bash "$evidence/rebuild.sh" "$d"
python3 "$evidence/checks.py" "$d" flags.json base high thin tight
python3 "$evidence/checks.py" "$d" tune.json base native v3 split
python3 bench/results/2026-12-17/compiler-pages/pairs.py "$d/first.json" \
    base="$d/base" nodes="$d/nodes" ir="$d/ir" --rounds 12
```
