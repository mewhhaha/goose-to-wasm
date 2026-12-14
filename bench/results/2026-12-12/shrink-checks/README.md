# Faster lifetime checks and memory copies

The portable compiler rebuilt the frozen compiler sources in **1.477 s** on the experimental wtime-aot runner. The previous version took **1.576 s**. The update won five of [eight pairs](coldcompact.json), with a **7.71% median time saving** within pairs. Execution of the guest itself took 9.95% less time by the same measure.

This run cleared the 1.5 s intermediate goal. Getting from 1.477 s to the 205 ms target would require another 7.2× speedup. Translation alone took 299 ms.

| Median | Before | Updated |
| --- | ---: | ---: |
| Process elapsed | 1.576 s | 1.477 s |
| Engine translation | 302 ms | 299 ms |
| Guest execution | 1,244 ms | 1,139 ms |
| Lifetime checks | 806 ms | 704 ms |
| Emitter optimization | 187 ms | 180 ms |
| Wasm backend | 569 ms | 375 ms |
| Wait for emitter | 0.7 ms | <0.1 ms |
| CPU seconds | 4.900 | 4.521 |
| User instructions, billions | 46.47 | 43.80 |
| Peak RSS, MiB | 1,222 | 1,223 |
| Other busy logical CPUs | 3.25 | 4.00 |

The [harness](../online-emission/bench.py) ran new processes in rotating order on a Ryzen 7 7800X3D under Linux. Both sides used three compiler jobs with private Wasm memories. Each process translated the compiler, read the full tree at `aeb051c`, compiled at `-O2` and wrote 9,892,635 bytes. The harness compared every byte and checked the worker counts. No daemon, profile, precompiled engine code, incremental cache or previous compiler output was used. The filesystem could be warm.

Each trial started after a one-second sample with at most 3.5 busy logical CPUs and at most 3% CPU pressure. Load changed during the trials. The updated compiler took longer in rounds 2, 3 and 7, when other work used 6.55–7.51 logical CPUs during the updated run and 2.66–3.24 during its control. The table shows separate medians. Paired savings use the median of 100 × (1 − updated / before) within each round. The parent checks lifetimes while the emitter runs, so some rows overlap.

## Where the time went

The lifetime checker used to search later statements for reads of a reference before working out whether the reference could point into the shrinking array. It now rules out unrelated local references first. When every live global holder has an empty reference set or a plain static reference without nested storage, it skips the global search. Changes to live references and global liveness invalidate the answer. Captures and parallel validators keep the full global check.

| [Instrumented lookup misses](reads.py) | Before | Updated |
| --- | ---: | ---: |
| Local queries | 12,967 | 6,392 |
| Nodes visited for locals | 2,076,966 | 647,294 |
| Global queries | 10,555 | 0 |
| Nodes visited for globals | 956,058 | 0 |

In [eight pairs using the first revision of the copy change on both sides](isolated.json) this compiler change alone saved 11.17% of lifetime checking time and 6.50% of total elapsed time. The compiler source was based on `92a1f95`.

On x64, the Store implementation of `memory.copy` copied backward whenever the destination address was higher. The [wtime change](https://github.com/mewhhaha/wtime/pull/5) uses backward copies only for overlapping ranges that need them. It checks bounds before comparing the actual addresses. In [eight regular-runner pairs](mainstore.json) at wtime `437504b`, the first copy revision saved 31.72% of backend time and 3.19% of CPU. Elapsed time was essentially unchanged (+0.01%) because the parent was still busy.

In a [six-round comparison with the first revision](component.json), the previous compiler and runner took 1.570 s. Updating only the checker took 1.585 s. Adding the revised [FastCompile tier](https://github.com/mewhhaha/wtime/pull/4) took 1.562 s. Adding the copy change brought it to 1.423 s. Improving one side can leave it waiting for the other. The [ungated run](matched1.json) and [earlier gated run](quiet.json) showed 9.91% and 9.72% paired savings. We also [rebuilt that runner](released.json) and measured 1.425 s → 1.297 s under lighter load. We replaced its copy helper after discovering a sorting regression. The current numbers use the smaller replacement.

## Reference runs

The [56-run comparison](controls.json) uses the current compiler throughout. The cached row starts a fresh process with a prebuilt engine image for the regular runner. All other rows include translation where applicable. These are separate measurements from the matched pairs.

| Compiler and host | Jobs | Median | Range | Peak RSS, MiB | Other busy CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.866 s | 0.827–0.902 | 394 | 3.58 |
| Native | 8 | 0.692 s | 0.629–0.744 | 622 | 3.85 |
| V8 | 3 | 2.014 s | 1.964–2.789 | 1,424 | 4.24 |
| wtime-aot regular | 3 | 1.884 s | 1.769–2.304 | 1,545 | 4.96 |
| wtime-aot FastCompile | 2 | 1.497 s | 1.439–1.587 | 1,223 | 4.48 |
| wtime-aot FastCompile | 3 | 1.528 s | 1.410–1.604 | 1,224 | 4.50 |
| wtime-aot prepared | 3 | 1.172 s | 1.123–1.240 | 993 | 3.74 |

The [reference harness](rebuild.py) waited up to five seconds for a quieter start and retained every trial. Background load differed between configurations. The two-job result alone cannot establish the cost of the third job. The [startup control](startup.json) counts instructions up to and including `--help`. FastCompile used 22.03 billion versus 34.08 billion on the regular host. Including a full three-job rebuild, those medians were 43.79 and 53.82 billion.

The [first comparison](initial-controls.json), [repeat under heavier load](repeat.json) and [initial startup counts](initial-startup.json) used the larger copy helper at `78ba457`. The two sets of full rebuilds allowed six and fourteen seconds of waiting per trial respectively.

## Runtime and correctness

The [artifact check](runtime.json) compared C, Wasm32, Wasm64 and standalone Linux x64 for eight examples and Mandelbrot. **All 36 outputs were byte-identical**. The x64 programs also produced the expected results, including the Mandelbrot checksum 1,038,538,536. Ordinary application execution continues to use the regular engine. FastCompile is opt-in. The [earlier runtime study](../cold-tiers/README.md) found that using a lighter compiler tier for arbitrary compute kernels can slow them down.

[Qualification](qualification.json) passed with an unprofiled fixed point, 54 native steps, 248 unit tests including two skips, 11,717 of 11,719 default cases and 4,773 of 4,779 memory64 cases. All gaps were expected. The 10,721 comparisons with `92a1f95` had no differences. [Logical lifetime state](fingerprints.txt) matched at all six checkpoints from the [fingerprint probe](../stage-speed/fingerprints.py). A [test with more than 64 globals](../../../../tests/test_holder_walks.py) checks that rebinding restores the required diagnostic. The [worker comparison](verification.json) covered diagnostics, fallback and output against native compilation on V8 and uncached FastCompile.

### Engine runtime

The copy change affects the Store host, so identical Wasm alone cannot establish equal runtime. We compared regular x64 Store at wtime `437504b` with that same revision plus the two commits in [wtime PR #5](https://github.com/mewhhaha/wtime/pull/5). The optional compiler runner uses the same helpers. There is no change to the default host pin.

The [first version](runtime-screen.json) raised a question about sorting. That host also lacked the input hook for Mandelbrot. We added [measurement hooks](diagnostic.patch) to both test hosts for benchmark input, thread CPU time and Linux user-mode instruction counts. The [first nine-program comparison](guest-runs.json) confirmed that sorting needed a closer look. The extra helper code had moved application code by 32 bytes. In [48 alternating pairs](sorting.json) on the same logical CPU within each pair, the median paired CPU time rose 6.01%.

The smaller implementation reuses checked end addresses and fits in the original space. Across [all nine x64 images](images.json), the text sections kept their sizes. The only changes were 137 bytes in two groups at the copy helpers. In [48 more sorting pairs](sorting-compact.json), the median paired CPU change was +0.28% and elapsed time fell 1.33%. We retained this revision.

The [application check](guest-compact.json) alternated the regular hosts 12 times per program. It checked the output every time. The machine was busy, so the shorter runs varied considerably. CPU time for the two long-running programs changed by −4.64% for sorting and −0.07% for Mandelbrot by paired medians. We found no repeatable slowdown with the smaller helper. The measurements cannot rule out every small difference.

The [Memory64 loops](copies-test.json) used 64 KiB copies in 24 alternating pairs. A disjoint copy to a higher address used 94.05% less CPU. The opposite direction used 4.66% less and the overlapping case used 0.98% more. The first two copied 256 MiB in total, the last 64 MiB. The [Store regression test](https://github.com/mewhhaha/wtime/blob/364356ffee952905589a4d164b1508e6daa394e4/tools/wtime-aot/host/tests/store_suite.rs) covers overlap, bounds, equal addresses and separate memory indices.

## Experiments left out

Two research patches to wtime's direct x64 emitter were screened separately. [Memory64 addresses](direct.patch) reached only 23,998 of 4,674,721 operations. [Also admitting memory growth](direct-grow.patch) reached 92,404 and trapped during the self-build. The [log](direct.log) records both. Neither patch is part of the runner.

An [allocator experiment](allocator.patch) deferred scanning blocks for local last uses. Across [three startup pairs](allocator.json) the median instruction count changed by about 0.5%, with no clear time saving. It was dropped. These diffs apply independently to the engine after the optional runner patch.

The next opportunity is to avoid repeated traversal of the same checked functions. Moving one scan to the emitter might hide tens of milliseconds if it finishes in time. A larger redesign would let validators exchange compact per-function summaries. It would have to preserve dependency ordering, diagnostics and the complete lifetime proof while fitting in private memories.

## Reproduction

Use Linux x86-64 with permission for user-mode performance counters, Python 3.14, Rust 1.99.1, Rust 1.99.0 for the engine checks, Node 26.13.1 and Clang 23. The [cold-runner preparation](../cold-tiers/README.md#verification-and-reproduction) describes the unprofiled builder `GW`, original host, frozen sources and reference output. Run it at `92a1f95` up to the build of `verified`, and build `ref.wasm` with `--pipeline` there. Set `X`, `GW`, `WT`, `OLD` and `NEW` to absolute paths. `OLD` and `NEW` are the unprofiled fixed-point native compilers before and after the change. The runner builder reads wtime `21fc8ba` from `WT` and applies the engine changes from `10c6b8b` and `364356f` for the optional build only. Build paths may affect runner hashes.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
P=bench/results/2026-12-12/shrink-checks
python3 -B host/wtime-aot/cold/build.py --quick --check --wtime "$WT" -o "$X/compact"
python3 -B selfhost/wasm-jobs/build.py --compiler "$GW" --pipeline -o "$X/sieve1.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$GW" --pipeline --v8 -o "$X/v8.wasm"
WAIT=265 MAX_BUSY=3.5 MAX_PRESSURE=0.03 python3 -B "$P/../online-emission/bench.py" \
  "$X" "$X/coldcompact.json" 8 baseline,verified,ref.wasm,3 combined,compact,sieve1.wasm,3
ln -s compact "$X/quick"
ln -s sieve1.wasm "$X/guest.wasm"
python3 -B "$P/startup.py" "$X"
WAIT=5 python3 -B "$P/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/runtime.py" "$OLD" "$NEW" "$(command -v wtime-aot)" "$X/runtime.json"
```

For the lookup counts, apply `reads.py` to each disposable source directory after the pipeline builder stages it. Recompile both guests and run the same full rebuild. Instrumented guests did not contribute to any timing.

For the engine-only checks use two diagnostic builds of the regular host. In a disposable checkout, apply [diagnostic.patch](diagnostic.patch) to `host/wtime-aot/src/main.rs`. Build the host with Rust 1.99.1 against local copies of `tools/wtime-aot/host` from wtime commits `437504b` and `364356f`. The latter contains just the two PR commits on top of the former. These runs used the Wasm32 artifacts from the [artifact check](runtime.py). The [image check](images.py) uses a new output file for every engine image and GNU objcopy to extract the text section. No cached image enters a timer.

```bash
python3 -B "$P/engine.py" "$NEW" "$BEFORE" "$AFTER" "$X/guest-compact.json" 12
python3 -B "$P/images.py" "$NEW" "$BEFORE" "$AFTER" "$X/images.json"
"$NEW" examples/sorting.goose --stdlib stdlib -O2 -o "$X/sorting.wasm"
python3 -B "$P/sorting.py" "$BEFORE" "$AFTER" "$X/sorting.wasm" "$X/sorting-compact.json" 48
.venv/bin/python -B "$P/copies.py" "$BEFORE" "$AFTER" "$X/copies-test.json" 24
```
