# Agent contributions and performance

The largest measured gains in this stretch followed the first Gemini/Neon commits on November 22, 2026. Across eight Gemini-credited batches that day, the cached Wasmtime self-build fell from **2.477 s to 0.738 s** and the native build from **1.913 s to 0.614 s** on the same frozen input. Claude and Codex had already delivered sizable gains on Blot2 checking, compiler rebuilds and cold startup. The week after Neon first appeared had **112 first-parent commits**, down from **177** in the preceding week. [First Neon commit][neon] · [Batch 1][batch1] · [Batch 8][batch8] · [Commit history][history]

## The November 22 compiler timeline

![Two lines show median rebuild times dropping across eight Neon batches. Cached Wasmtime goes from 2.48 to 0.74 seconds. Native goes from 1.91 to 0.61 seconds.](bench/charts/agent-eval/rebuild-timeline.svg)

The first batch promoted values from stack slots to Wasm locals and removed unused activation frames. On `sorting`, guest runtime fell from **182.7 ms to 125.4 ms**. The second batch skipped lifetime work on inert values and clean frames. That batch roughly halved the time spent in lifetime checking and had the largest paired full-rebuild gain of the eight. It also raised compiler CPU time by **3.4%** across the small-program Wasm catalog, where the up-front analysis cost weighed more heavily. [Local promotion and sorting][batch1] · [Lifetime fast paths and small-program results][batch2]

The next six batches streamlined Wasm emission, combined passes, avoided copies, interned identifiers, compacted lifetime records and cached repeated reads and effects. Across the series, the cached Wasmtime compiler retired **65% fewer instructions** and the generated portable Wasm shrank from **7.38 MB to 5.90 MB**. That records both less compiler work and changes to the code it generated. The end-to-end reduction compares medians from the first and last benchmark sessions. The individual reports supply the adjacent paired runs. [Batch 3][batch3] · [Batch 4][batch4] · [Batch 5][batch5] · [Batch 6][batch6] · [Batch 7][batch7] · [Batch 8][batch8]

## Performance milestones

![Horizontal bars show time saved against each study's baseline. The largest reductions are 75 percent for Blot2 lifetime checking and 70 percent for cached Wasmtime self-builds. One small-program benchmark slows down.](bench/charts/agent-eval/performance-milestones.svg)

Each bar compares a benchmark with its own baseline. Hatching marks inferred credit. The two Blot2 lifetime studies used the same `6ad5fbb` revision under different setups. The November 17 study measured CPU time and retained 38 diagnostic lines. The November 25 study measured wall time and retained one diagnostic. The November 20 and November 22 self-build studies used different frozen Goose inputs. [November 17 Blot2 study][claude-blot] · [November 20 samples][codex-campaign] · [November 22 baseline][batch1] · [November 25 Blot2 study][blot-lifetime]

| Date | Change | Recorded result |
| --- | --- | --- |
| Nov 17 | Look up captured bindings by function body. Claude credited. | Blot2 lifetime checking fell from **303 to 123 CPU s**. [Benchmark][claude-blot] |
| Nov 20–21 | Optimize the frontend and share emitter helpers. Codex credited. | Cached Wasmtime rebuilds fell from **3.153 to 2.617 s** in the November 20 campaign. In a separate November 21 study, sharing writer functions cut package size from **4.39 to 3.08 MB** and cold rebuild time from **5.62 to 4.53 s**. Cached rebuild time was essentially flat. [November 20 samples][codex-campaign] · [November 21 benchmark][codex-writers] |
| Nov 23 | Simplify generated native C. Gemini credited. | Self-build time with the GCC-built compiler fell from **2.016 to 0.919 s**. The emitted Wasm matched byte for byte. [Benchmark and commit][gcc] |
| Nov 25 | Redesign class-keyed lifetime checking. Gemini credited. | The Blot2 `6ad5fbb` check fell from **70.61 to 17.43 s** and peak RSS from **7.89 to 4.80 GiB**. [Benchmark][blot-lifetime] |
| Nov 27 | Shrink generated Wasm64 and use a faster Wasmtime JIT. Likely Neon. | The unprofiled cold compile-to-Fibonacci loop fell from **4.72 to 2.79 s** on frozen Blot2 `98f277f2`. [Benchmark][blot-cold] |
| Nov 28 | Reuse compiled functions in the x64 AOT host. Likely Neon. | The host compile-and-run stage for Fibonacci fell from **503.6 to 219.4 ms** with incremental caching. The complete scalar edit loop took **742 ms** with the profiled compiler. [Benchmark][blot-aot] |
| Nov 29 | Release more incremental compiler and host improvements. Likely Codex for Snapshots 80–81, building on the likely Neon work in Snapshot 79. | On the published Linux x64 downloads, v2026.4-11 → v2026.4-12 cut scalar edit-to-Fibonacci from **701 to 562 ms** and structural edits from **805 to 645 ms**. [Release measurements][published] |

## Who contributed what

![Stacked bars show recorded Claude, Codex and Gemini credits, followed by hatched bars for inferred Neon and Codex credit. Four favicon commits are unresolved.](bench/charts/agent-eval/commit-attribution.svg)

| Author dates | First-parent commits | Recorded Claude only | Recorded Codex only | Recorded Gemini only | Recorded Gemini + Codex | Likely Neon | Likely Codex | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nov 15–21 | 177 | 60 | 117 | 0 | 0 | 0 | 0 | 0 |
| Nov 22–28 | 112 | 0 | 0 | 54 | 3 | 49 | 2 | 4 |
| Nov 29 through the audit cutoff | 13 | 0 | 0 | 0 | 0 | 2 | 11 | 0 |

- **Claude** helped get the self-hosted compiler running as a Direct Wasm and then Wasm64 module. The Blot2 profiling work found a repeated syntax-tree walk and replaced it with indexed lookup by function body, preserving the measured checker state and diagnostics. [First Direct Wasm self-build][claude-wasm] · [Wasm64 self-build][claude-memory64] · [Blot2 profile and checks][claude-blot]
- **Codex** is credited on the pre-Neon compiler optimization and measurement work, including the shared emitter change, and on a shadow-mode lifetime scheduler study. The scheduler screen found only about **19 ms** of potentially avoidable work and flagged four cases where a skip would have dropped state changes. Codex also shares credit on the later conformance commit that recorded **10,799/10,801** default and **6,022/6,022** native conformance cases. [Shared emitters][codex-writers] · [Scheduler study][scheduler] · [Conformance commit][conformance]
- **Gemini/Neon** is credited on the compiler rebuild series, the native C codegen work and the class-keyed checker redesign. The credited work also shipped capabilities beyond speed. The C-host interface ran **18/18** archived Blot2 benchmarks bit-exact against Rust using a one-line workaround in the frozen Blot2 source. Other commits added macOS and Windows builds and put all nine official Goose graphics examples in the browser. [C-host qualification][blot-c-host] · [Platform ports][platforms] · [Web runtime and examples][web]
- **The later Blot2 edit loop appears to be a handoff.** Neon likely introduced reusable lifetime certificates, incremental x64 AOT caching and resident `--watch`. Codex likely added warning replay, Linux file notifications, incremental summary updates and the Snapshot 80–81 follow-ups. This is mixed credit for the workstream. Three earlier commits explicitly record mixed credit on individual commits. [Lifetime certificates][cache] · [Incremental AOT][aot] · [Snapshot 79][snapshot79] · [Watch follow-ups][watch] · [Recorded joint conformance work][conformance]

The record supports a narrower conclusion about agent performance. Neon is credited on several of the largest measured improvements to the self-build and Blot2 checker, while Claude and Codex established capabilities and benchmarks that the later work built on. The agents worked on different tasks at different points in the project. Commit history gives attribution and measured outcomes for specific changes. A model-level productivity comparison would need comparable tasks, time spent and review effort.

## Inferred credit for the 68 commits without agent trailers

The best fit is **51 likely Neon, 13 likely Codex and four unresolved**. Two of the Codex assignments are especially tentative. The Git author and committer are the same across this span, so the inference comes from commit wording, how work is split across commits, and which benchmark or release artifacts each change continues. These judgments assign project-level credit without establishing the exact harness session, model version, or division of review work.

| Commits | Count | Inferred credit | Evidence |
| --- | ---: | --- | --- |
| [`8af72fa` through `a5abb23`][parallel-range] | 11 | Neon | The compiler-throughput study groups the worker pool, packed AST and parallel stages under numbered batches. The qualification footer on `3d2782e` lists fixed-point hashes, unit counts and 10,059/10,061 identical outputs in the same format as nearby Antigravity-credited work. [Throughput evidence][throughput] · [Credited comparison][neon-control] |
| [`7970825` through `7802889`][nov27-range] | 24 | Neon | The four Blot2 batches and four-lever follow-up share the same benchmark inputs and qualification vocabulary. The later guide, stdlib sync and diagnostics are carried through Snapshot 75 in the same release sequence. [Turnaround study][blot-cold] · [Four-lever study][levers] |
| `e0d95bd`, `d1f9ae9`, `09b3d21`, `f967a31`, `6c61872`, `36ba051`, `1fae285`, `ca2a10b`, `81d9791`, `f350466`, `ccd8e0c`, `9827f0f`, `81b6468`, `190ba2e` | 14 | Neon | The AOT integration, benchmarks and chart edits feed the Snapshot 76–78 releases. The detailed `9827f0f` and `81b6468` messages retain the file-by-file bullet lists, named qualification runs and benchmark ledgers. [AOT study][blot-aot] · [Per-island cache study][islands] |
| [`a46d856` and `494a139`][snapshot79-range] | 2 | Neon | The upstream sync and the release pair continue the same version-bump, seed/profile hashes and qualification-summary format. [Snapshot 79 release commit][snapshot79] |
| [`26e0aaf`][overview-paired] and [`86db726`][overview-examples] | 2 | Codex, lower confidence | The two short, closely spaced edits replace the preceding overview’s speedup bars and KPI cards with paired elapsed times and an example-build median. That resembles earlier Codex-credited chart edits, but the evidence here is editorial style and the diff. [Credited chart comparison][codex-chart] |
| [`1b056c7`][warning-replay] | 1 | Codex | The focused warning-replay commit introduces the plain-prose, raw-sample and shared-host caveat format used again in the Snapshot 80–81 follow-ups. Its reproduction driver is reused by the later compile-speed campaign. [Warning replay study][warning-study] · [Compile-speed campaign][compile-campaign] |
| [`e8fec1f` through `8ba407c`][followup-range] | 10 | Codex | Small commits separate implementation, combined measurements, rejected experiments and download verification. The paired runs and lifetime-state fingerprints echo the earlier credited Codex work, with performance gains called out alongside null or negative results. [Compile-speed campaign][compile-campaign] · [Rejected experiment results][rejected-followups] · [Published download measurements][published] |
| [`c66bebe`][favicon-small], [`e70d18b`][favicon-combined], [`e2c8676`][favicon-vector], [`a752f51`][favicon-purple] | 4 | Unresolved | The commits share favicon assets and build-script edits. Their one-line messages and small diffs give little basis for assigning an agent. |

## Audit method

The audit pins `main` at [`8ba407c`][cutoff]. It counts each first-parent commit once by Git author date, using the author and `Co-authored-by` trailers to recognize Claude, Codex and Gemini Code Assist/Antigravity. The first Gemini trailer is on [`48c11e9`][neon]. Shared credit occupies one category. The second pass reviews the 68 first-parent commits in `f746c6e..8ba407c` and records the evidence for each inferred group above. The chart includes documentation, benchmark and release commits alongside code changes. [Future commit credit rules](AGENTS.md#agent-credit)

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
[parallel-range]: https://github.com/mewhhaha/goose-to-wasm/compare/f746c6e...a5abb23
[throughput]: bench/results/2026-11-26/compiler-throughput/README.md
[neon-control]: https://github.com/mewhhaha/goose-to-wasm/commit/30df962
[nov27-range]: https://github.com/mewhhaha/goose-to-wasm/compare/a5abb23...7802889
[levers]: bench/results/2026-11-27/four-levers-campaign/README.md
[islands]: bench/results/2026-11-28/arch-parallel-incremental/README.md
[snapshot79-range]: https://github.com/mewhhaha/goose-to-wasm/compare/1b056c7...494a139
[snapshot79]: https://github.com/mewhhaha/goose-to-wasm/commit/494a139
[overview-paired]: https://github.com/mewhhaha/goose-to-wasm/commit/26e0aaf
[overview-examples]: https://github.com/mewhhaha/goose-to-wasm/commit/86db726
[codex-chart]: https://github.com/mewhhaha/goose-to-wasm/commit/c73e173
[warning-replay]: https://github.com/mewhhaha/goose-to-wasm/commit/1b056c7
[warning-study]: bench/results/2026-11-29/blot2-rebuilds/README.md
[compile-campaign]: bench/results/2026-11-29/compile-speed-campaign/README.md
[followup-range]: https://github.com/mewhhaha/goose-to-wasm/compare/494a139...8ba407c
[rejected-followups]: bench/results/2026-11-29/snapshot80-followups/experiments/README.md
[favicon-small]: https://github.com/mewhhaha/goose-to-wasm/commit/c66bebe
[favicon-combined]: https://github.com/mewhhaha/goose-to-wasm/commit/e70d18b
[favicon-vector]: https://github.com/mewhhaha/goose-to-wasm/commit/e2c8676
[favicon-purple]: https://github.com/mewhhaha/goose-to-wasm/commit/a752f51
