# Direct Wasm memory layouts, 2026-12-10

Coalescing fixed the dynamic heap's 16 MiB lockstep-growth trap without profiling. A smaller profile floor also handled skewed, pinned allocations at baseline speed once trained. Multi-memory preserved those aliases without training and saved substantial linear memory on the self-hosted compiler, but routing every load and store made ordinary sorting much slower. Wasmtime's memory-count limit also ruled out one memory per region for the self-hosted compiler.

## Matched runs

Each value is median V8 `_start` time in milliseconds and main-instance grown linear memory in MiB. All arms use a 16 MiB budget per instance except the indicated 12 MiB row. Both thread workloads use four workers. Node's per-process peak RSS includes the workers. Every successful run produced byte-identical stdout to the large-budget fixed reference. Failed runs timed until the trap and are excluded from speed comparisons.

| Workload | Fixed | Profile | Smaller floor | Dynamic | Coalescing | Multi-memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `life` | 10.5 / 16.00 | 10.7 / 16.00 | 10.9 / 16.00 | 10.4 / 1.00 | 10.4 / 1.00 | 34.3 / 1.44 |
| `sorting` | 168.6 / 12.81 | 170.3 / 14.44 | 168.3 / 13.38 | 167.5 / 1.00 | 166.6 / 1.00 | 1942.7 / 1.62 |
| `many_small_one_big` | trap | 7.5 / 16.00 | 7.5 / 16.00 | 8.9 / 8.56 | 9.2 / 8.56 | 60.8 / 12.88 |
| `sorting_750k` | trap | 138.9 / 16.00 | 136.2 / 16.00 | 137.5 / 12.56 | 139.4 / 12.56 | 865.0 / 9.88 |
| `interleaved_4x2m` | 6.9 / 16.00 | 6.9 / 16.00 | 6.9 / 16.00 | trap | 8.0 / 9.88 | 62.7 / 8.88 |
| `loop_churn_80m` | 50.8 / 16.00 | 50.5 / 16.00 | 50.6 / 16.00 | 50.2 / 1.00 | 52.5 / 1.00 | 361.2 / 1.19 |
| `push_growth_micro` | 14.1 / 16.00 | 13.7 / 16.00 | 13.5 / 16.00 | 15.3 / 8.56 | 15.3 / 5.88 | 122.2 / 5.19 |
| `mandelbrot_tiles` | 1783.1 / 16.00 | 1795.0 / 16.00 | 1433.3 / 16.00 | 1271.2 / 1.00 | 1323.7 / 1.00 | 2052.2 / 1.19 |
| `queue_pipeline` | 34.0 / 16.00 | 34.4 / 16.00 | 33.7 / 16.00 | 34.2 / 8.31 | 34.0 / 8.31 | 41.6 / 1.31 |
| `sorting_750k_w64` | trap | 144.6 / 16.00 | 141.1 / 16.00 | 140.4 / 12.56 | 143.0 / 12.56 | 885.0 / 9.88 |
| `many_small_one_big_12mib` | trap | trap | 8.0 / 12.00 | 9.2 / 8.56 | 9.2 / 8.56 | trap |
| `stable_aliases` | trap | trap | 8.1 / 16.00 | trap | trap | 90.3 / 10.31 |

- **Fixed layouts.** Changing the floor from the observed mean to one sixteenth of an equal share left enough room for both the 12 MiB asymmetric case and `stable_aliases` at 16 MiB. Both used half-size inputs to train. The pinned alias test keeps a reference and slice live while the owner grows, copies into another region, and writes bytes received from the host. A different demand distribution can exhaust a region when the profile's slack is smaller. `life`, `sorting`, and `mandelbrot_tiles` were trained in-sample because this corpus has one fixed input for each.
- **Dynamic heaps.** Reuse of adjacent free extents reduced `push_growth_micro` from 8.56 to 5.88 MiB at the same measured V8 runtime. The 16 MiB lockstep case needed 9.88 MiB with coalescing. Its runtime was 8.0 ms on V8 and 5.8 ms on Wasmtime, versus 6.9 ms and 4.7 ms respectively for fixed layout. Address-ordered first fit makes allocation and free take time proportional to the number of free extents in the worst case.
- **Multi-memory.** `stable_aliases` succeeded in 10.31 MiB with no training. The 12 MiB asymmetric case exhausted its budget after page rounding across the many small live regions. The 16 MiB version needed 12.88 MiB versus 8.56 MiB in both heap implementations. The 750k sort needed 9.88 MiB versus 12.56 MiB under either heap, but ran 6.3× slower than the segregated heap on V8 and 11.3× slower on Wasmtime. The four-worker queue case used 1.31 MiB in the main instance and about 135 MiB host RSS. The original heap used 8.31 MiB in the main instance and about 136 MiB RSS.

## Self-hosted compiler smoke

An `-O0` memory64 compiler compiled `examples/squares.goose` at `-O0` and emitted the same 854 bytes across four trials per arm. The fixed, dynamic and coalescing modules declared a 4 GiB maximum. Multi-memory used a 64 GiB virtual layout and the same 4 GiB grown-page budget.

| V8 layout | `_start` ms | Engine total ms | Grown MiB | Module bytes |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 61.43 | 68.49 | 3044.13 | 7,843,229 |
| Dynamic | 70.20 | 77.89 | 2965.25 | 8,592,540 |
| Coalescing | 70.33 | 78.47 | 2965.25 | 8,592,786 |
| Multi-memory | 62.40 | 74.79 | 8.44 | 8,809,627 |

The fixed emitter planned 949 regions. The rewritten module contains 951 memories including activation and auxiliary storage. V8 14.6.202.34-node.40 ran it. Wasmtime 50.0.1 rejected that module because it accepts at most 100 memories. An independent validation probe also rejected 101 and accepted 100 on Wasmtime. Grown pages describe the module's linear footprint and do not estimate host RSS.

A separate full self-compile initially exhausted a 64 GiB virtual layout after growing 318.31 MiB of backing memory. The largest region had reached an equal-partition boundary while much of the physical budget was unused. Widening the virtual layout to 256 GiB let the 951-memory compiler emit a byte-identical `-O2` compiler in 28.0 seconds on V8 with 369.13 MiB of grown pages and a 4 GiB physical cap. This was a single run on a wider virtual layout. The [full self-compile observations](selfhost-full.json) record both attempts.

## Reproduction

[measure.py](measure.py) records exit codes, stdout hashes, module sizes and hashes, four raw timing samples per engine, and peak RSS. The build column in the raw report records one build per arm. For multi-memory it is the post-link rewrite duration, with the large fixed reference compiled separately. [results.json](results.json) and [selfhost.json](selfhost.json) contain the observations. The two added holdout rows were recorded in a separate run with identical binaries and flags.

The baseline is `91310423b12d9f2a0adb2e7a6a4d3272d7680f7a`. The original dynamic heap and its workloads are from `2ac92981326333b71a1e6b3c911c69171c149cca`. The smaller-floor candidate is `28e0f78` and the coalescing candidate is `c375e71`. Their compiler binaries were built from their corresponding experiment branches using the baseline compiler's `--target c -O2` output and Clang 23 (`-std=gnu11 -O2 -lm -ldl -pthread`). All arms target `-O2 --wasm-region-stats` except the self-hosted compiler smoke. The sample order alternated forward and backward and rotated once per pair. The reference uses the pinned Rust Wasmtime host and an equal 1 GiB layout. Hosts under test are Node 26.13.1 (V8) and the Wasmtime 50.0.1 Python host, with Node-only worker runs. Hardware was a Ryzen 7 7800X3D. WABT was 1.0.42.

```sh
.venv/bin/python bench/results/2026-12-10/wasm-memory-layouts/measure.py \
  --baseline /path/to/baseline-goosew --dynamic /path/to/dynamic-goosew \
  --profile /path/to/profile-goosew --coalescing /path/to/coalescing-goosew \
  --dynamic-root /path/to/pr-14-checkout --wasmtime /path/to/goose-wasmtime \
  --node /path/to/node --output build/wasm-layout-comparison
```
