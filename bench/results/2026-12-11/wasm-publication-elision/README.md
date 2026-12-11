# Omit unused scoped publication calls in Direct Wasm

When code generation produces no scoped owner-header or prefix mapping, calls that look up or propagate those mappings have no effect. The region backend now first emits without them. An attempt to create a mapping aborts that emission and retries with the normal helpers. Resident builds track which bodies publish mappings as part of body replay. An edit that can change the module’s emission mode takes the full rebuild path. The heap backend’s separate forwarding resolver still handles heap relocation.

## Hosted compiler

All compiler modules use the sources, standard library and examples from `221ce5d`. The two compilers target Wasm64 at the indicated optimization level, with region statistics and a 4 GiB cap. We alternated order on each runner and compared successful output byte for byte with the native compiler. The numbers are guest execution medians in milliseconds. There are five samples per engine and layout for `maze` and `sorting`, with three on interpreted wtime, and one sample for each remaining example. AOT uses warm compiled artifacts. V8 and wtime use fresh module instances. The host was a Ryzen 7 7800X3D, Node 26.13.1 with V8 14.6, the wtime interpreter, and the Goose wtime-aot wrapper built against `dd42e745`. Binary hashes and all example results are in [results.json](results.json).

![Guest time for maze and sorting before and after the change, with the compiler built at -O0](hosted_compile_time.svg)

| Hosted compiler | Input | V8 before → after | wtime before → after | wtime-aot before → after |
| --- | --- | ---: | ---: | ---: |
| `-O0` | `maze` | 373.49 → 168.12 | 2,598.69 → 513.39 | 19.59 → 10.95 |
| `-O0` | `sorting` | 860.32 → 453.77 | 5,011.91 → 1,294.33 | 45.04 → 17.03 |
| `-O2` | `maze` | 875.99 → 426.60 | 2,202.73 → 436.94 | 32.06 → 11.29 |
| `-O2` | `sorting` | 1,068.12 → 622.54 | 5,073.54 → 1,043.49 | 63.60 → 19.49 |

The `-O0` module lost all 275,844 calls to the prefix lookup helper. Module size fell from 7,846,759 to 6,323,499 bytes. The `-O2` module fell from 12,795,164 to 10,284,425 bytes. The trial measures execution of the emitted Wasm. Compiling a program that needs a mapping can now take a second emission pass.

## Paging control

A separate run compared the same optimized `-O0` emitter with fixed regions and the local post-link page pool. The fixed module had room to run under a 4 GiB cap. The paged module completed `maze` under a 72 MiB cap, using 69 MiB of linear memory on all three engines. Median guest time was 348 versus 351 ms on V8, 1,112 versus 3,630 ms on wtime, and 15.7 versus 30.9 ms on wtime-aot, fixed then paged. Both layouts produced the same bytes. Host RSS was outside this comparison. Paging remains a separate experiment.

## Qualification

The compiler reached a bootstrap fixed point. Both Direct Wasm widths and the curated V8 contracts had zero unexpected failures. The unit suite and the targeted wtime and thread tests passed. Four prefix-resolution fixtures still produced the previous bytes. The watch regression adds and removes a publisher, comparing every resident build with a cold build. Of 10,721 comparisons against the prior compiler, 546 changed Wasm artifacts at `-O2`. Exit codes and diagnostics agreed. [Qualification summary](qualification.json)

## Reproduction

Build unmodified `221ce5d` and the candidate. Freeze their shared inputs, then run [measure.py](measure.py) for each engine. Use the same host builds for both arms.

```sh
mkdir -p build/publication-inputs
git archive 221ce5d selfhost stdlib native examples | tar -x -C build/publication-inputs
python3 bench/results/2026-12-11/wasm-publication-elision/measure.py \
  --before "$BASELINE" --after "$CANDIDATE" --node "$NODE" \
  --wtime "$WTIME" --wtime-aot "$WTIME_AOT" --frozen build/publication-inputs \
  --engine aot --output build/publication-aot
```

Run `python3 plot.py` with Matplotlib to regenerate the chart from the recorded `results.json`.
