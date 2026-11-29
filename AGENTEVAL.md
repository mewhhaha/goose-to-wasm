# Agent contributions and performance

The largest measured gains in this stretch followed the first Gemini/Neon commits on November 22, 2026. Across eight Gemini-credited batches that day, the cached Wasmtime self-build fell from **2.477 s to 0.738 s** and the native build from **1.913 s to 0.614 s** on the same frozen input. Claude and Codex had already delivered sizable gains on Blot2 checking, compiler rebuilds and cold startup. The week after Neon first appeared had **112 first-parent commits**, down from **177** in the preceding week. [First Neon commit][neon] · [Batch 1][batch1] · [Batch 8][batch8] · [Commit history][history]

## The November 22 compiler timeline

![Two lines show median rebuild times dropping across eight Neon batches. Cached Wasmtime goes from 2.48 to 0.74 seconds. Native goes from 1.91 to 0.61 seconds.](bench/charts/agent-eval/rebuild-timeline.svg)

The first batch promoted values from stack slots to Wasm locals and removed unused activation frames. On `sorting`, guest runtime fell from **182.7 ms to 125.4 ms**. The second batch skipped lifetime work on inert values and clean frames. That batch roughly halved the time spent in lifetime checking and had the largest paired full-rebuild gain of the eight. It also raised compiler CPU time by **3.4%** across the small-program Wasm catalog, where the up-front analysis cost weighed more heavily. [Local promotion and sorting][batch1] · [Lifetime fast paths and small-program results][batch2]

The next six batches streamlined Wasm emission, combined passes, avoided copies, interned identifiers, compacted lifetime records and cached repeated reads and effects. Across the series, the cached Wasmtime compiler retired **65% fewer instructions** and the generated portable Wasm shrank from **7.38 MB to 5.90 MB**. That records both less compiler work and changes to the code it generated. The end-to-end reduction compares medians from the first and last benchmark sessions. The individual reports supply the adjacent paired runs. [Batch 3][batch3] · [Batch 4][batch4] · [Batch 5][batch5] · [Batch 6][batch6] · [Batch 7][batch7] · [Batch 8][batch8]

## Performance milestones

![Horizontal bars show time saved against each study's baseline. The largest reductions are 75 percent for Blot2 lifetime checking and 70 percent for cached Wasmtime self-builds. One small-program benchmark slows down.](bench/charts/agent-eval/performance-milestones.svg)

Each bar compares a benchmark with its own baseline. The two Blot2 lifetime studies used the same `6ad5fbb` revision under different setups. The November 17 study measured CPU time and retained 38 diagnostic lines. The November 25 study measured wall time and retained one diagnostic. The November 20 and November 22 self-build studies used different frozen Goose inputs. [November 17 Blot2 study][claude-blot] · [November 20 samples][codex-campaign] · [November 22 baseline][batch1] · [November 25 Blot2 study][blot-lifetime]

| Date | Change | Recorded result |
| --- | --- | --- |
| Nov 17 | Look up captured bindings by function body. Claude credited. | Blot2 lifetime checking fell from **303 to 123 CPU s**. [Benchmark][claude-blot] |
| Nov 20–21 | Optimize the frontend and share emitter helpers. Codex credited. | Cached Wasmtime rebuilds fell from **3.153 to 2.617 s** in the November 20 campaign. In a separate November 21 study, sharing writer functions cut package size from **4.39 to 3.08 MB** and cold rebuild time from **5.62 to 4.53 s**. Cached rebuild time was essentially flat. [November 20 samples][codex-campaign] · [November 21 benchmark][codex-writers] |
| Nov 23 | Simplify generated native C. Gemini credited. | Self-build time with the GCC-built compiler fell from **2.016 to 0.919 s**. The emitted Wasm matched byte for byte. [Benchmark and commit][gcc] |
| Nov 25 | Redesign class-keyed lifetime checking. Gemini credited. | The Blot2 `6ad5fbb` check fell from **70.61 to 17.43 s** and peak RSS from **7.89 to 4.80 GiB**. [Benchmark][blot-lifetime] |
| Nov 27 | Shrink generated Wasm64 and use a faster Wasmtime JIT. | The unprofiled cold compile-to-Fibonacci loop fell from **4.72 to 2.79 s** on frozen Blot2 `98f277f2`. [Benchmark][blot-cold] |
| Nov 28 | Reuse compiled functions in the x64 AOT host. | The host compile-and-run stage for Fibonacci fell from **503.6 to 219.4 ms** with incremental caching. The complete scalar edit loop took **742 ms** with the profiled compiler. [Benchmark][blot-aot] |
| Nov 29 | Release more incremental compiler and host improvements. | On the published Linux x64 downloads, v2026.4-11 → v2026.4-12 cut scalar edit-to-Fibonacci from **701 to 562 ms** and structural edits from **805 to 645 ms**. [Release measurements][published] |

## Who contributed what

![Stacked bars show Claude and Codex credits in the first week, Gemini credits from November 22 to 26, and commits without tracked agent credits from November 27 to 29.](bench/charts/agent-eval/commit-attribution.svg)

| Author dates | First-parent commits | Claude only | Codex only | Gemini only | Gemini + Codex | No tracked credit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nov 15–21 | 177 | 60 | 117 | 0 | 0 | 0 |
| Nov 22–28 | 112 | 0 | 0 | 54 | 3 | 55 |
| Nov 29 through the audit cutoff | 13 | 0 | 0 | 0 | 0 | 13 |

- **Claude** helped get the self-hosted compiler running as a Direct Wasm and then Wasm64 module. The Blot2 profiling work found a repeated syntax-tree walk and replaced it with indexed lookup by function body, preserving the measured checker state and diagnostics. [First Direct Wasm self-build][claude-wasm] · [Wasm64 self-build][claude-memory64] · [Blot2 profile and checks][claude-blot]
- **Codex** is credited on the pre-Neon compiler optimization and measurement work, including the shared emitter change, and on a shadow-mode lifetime scheduler study. The scheduler screen found only about **19 ms** of potentially avoidable work and flagged four cases where a skip would have dropped state changes. Codex also shares credit on the later conformance commit that recorded **10,799/10,801** default and **6,022/6,022** native conformance cases. [Shared emitters][codex-writers] · [Scheduler study][scheduler] · [Conformance commit][conformance]
- **Gemini/Neon** is credited on the compiler rebuild series, the native C codegen work and the class-keyed checker redesign. The credited work also shipped capabilities beyond speed. The C-host interface ran **18/18** archived Blot2 benchmarks bit-exact against Rust using a one-line workaround in the frozen Blot2 source. Other commits added macOS and Windows builds and put all nine official Goose graphics examples in the browser. [C-host qualification][blot-c-host] · [Platform ports][platforms] · [Web runtime and examples][web]
- **Later commits without tracked agent credit** carried the gains into the everyday Blot2 edit loop. They added reusable lifetime certificates, incremental x64 AOT caching and watch-build improvements. The public Linux download measurements show the effect in the shipped workflow. [Lifetime certificates][cache] · [Incremental AOT][aot] · [Watch follow-ups][watch] · [Release measurements][published]

The record supports a narrower conclusion about agent performance. Neon is credited on several of the largest measured improvements to the self-build and Blot2 checker, while Claude and Codex established capabilities and benchmarks that the later work built on. The agents worked on different tasks at different points in the project. Commit history gives attribution and measured outcomes for specific changes. A model-level productivity comparison would need comparable tasks, time spent and review effort.

## Audit method

The audit pins `main` at [`8ba407c`][cutoff]. It counts each first-parent commit once by Git author date, using the author and `Co-authored-by` trailers to recognize Claude, Codex and Gemini Code Assist/Antigravity. The first Gemini trailer is on [`48c11e9`][neon]. Shared credit occupies one category. Commits with no recognized credit remain unattributed. The chart includes documentation, benchmark and release commits alongside code changes.

```sh
git log --first-parent \
  --format='%h%x09%as%x09%an%x09%(trailers:key=Co-authored-by,valueonly)' 8ba407c
```

The figures use the checked-in benchmark records linked above. The November 22 line plots the first baseline and each batch’s candidate median on frozen `9a6040a`. Milestone percentages use the reduction relative to the corresponding study’s baseline. The small-program row uses its reported geometric mean. See the individual reports for commands, input hashes, compiler options and output checks.

[neon]: https://github.com/mewhhaha/goose-to-wasm/commit/48c11e9
[history]: https://github.com/mewhhaha/goose-to-wasm/commits/8ba407c/
[cutoff]: https://github.com/mewhhaha/goose-to-wasm/commit/8ba407c
[batch1]: bench/results/2026-11-22/wasm-local-codegen/README.md
[batch2]: bench/results/2026-11-22/lifetime-fast-paths/README.md
[batch3]: bench/results/2026-11-22/wasm-emitter-and-codegen/README.md
[batch4]: bench/results/2026-11-22/lifetime-pass-and-zero-copy/README.md
[batch5]: bench/results/2026-11-22/frontend-interning-and-backend-fusion/README.md
[batch6]: bench/results/2026-11-22/lifetime-compaction-and-codegen-fastpaths/README.md
[batch7]: bench/results/2026-11-22/zero-copy-borrows-and-frontend-fastpaths/README.md
[batch8]: bench/results/2026-11-22/readback-cache-and-pipeline-fastpaths/README.md
[claude-blot]: bench/results/2026-11-17/blot2-captured-reads/README.md
[claude-wasm]: https://github.com/mewhhaha/goose-to-wasm/commit/6b8bd39
[claude-memory64]: https://github.com/mewhhaha/goose-to-wasm/commit/0df4b50
[codex-campaign]: bench/results/2026-11-20/small-build-frontend/campaign.json
[codex-writers]: bench/results/2026-11-21/shared-emitters/README.md
[scheduler]: bench/results/2026-11-21/lifetime-scheduler/README.md
[gcc]: https://github.com/mewhhaha/goose-to-wasm/commit/071d65d
[blot-lifetime]: bench/results/2026-11-25/blot2-lifetime-algo/README.md
[conformance]: https://github.com/mewhhaha/goose-to-wasm/commit/90917c8
[blot-c-host]: bench/results/2026-11-24/blot2-chost-and-native-build/README.md
[blot-cold]: bench/results/2026-11-27/blot2-turnaround/README.md
[blot-aot]: bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/README.md
[published]: selfhost/results/2026-11-29/snapshot-81/README.md#published-linux-downloads
[platforms]: https://github.com/mewhhaha/goose-to-wasm/commit/7208629
[web]: https://github.com/mewhhaha/goose-to-wasm/commit/a46c7e2
[cache]: https://github.com/mewhhaha/goose-to-wasm/commit/0496493
[aot]: https://github.com/mewhhaha/goose-to-wasm/commit/36ba051
[watch]: https://github.com/mewhhaha/goose-to-wasm/commit/2d49369
