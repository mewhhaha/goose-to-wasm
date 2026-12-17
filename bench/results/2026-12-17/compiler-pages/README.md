# Compiler memory on Linux · December 17, 2026

The Linux source build saved **8.79% and 7.71%** in two low-contention Ryzen 7 7800X3D series against Snapshot 96. This cost about 90 MiB more peak memory. With a fresh upstream Goose build as reference, the two medians reached **993× and 957×**. The first median clears 1,000× against the earlier reference. The result depends on the processor, kernel configuration and measurement window.

| Host and trials | Snapshot 96 | Deferred saves only | 512 KiB prefix only | Paired saving vs Snapshot 96 | Median peak RSS, stable → new |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Ryzen · 12 rounds](ryzen.json) | 279.36 ms | 275.88 ms | 254.84 ms | 8.79% | 544 → 633 MiB |
| [Ryzen · 30 rounds](ryzen-confirm.json) | 290.10 ms | 282.53 ms | 264.34 ms | 7.71% | 543 → 635 MiB |
| [EPYC 9V74 · 1](epyc-1.json) | 582.05 ms | 575.32 ms | 398.37 ms | 31.25% | 467 → 605 MiB |
| [EPYC 9V74 · 2](epyc-2.json) | 558.63 ms | 549.08 ms | 378.94 ms | 31.80% | 467 → 607 MiB |
| [EPYC 9V45](matched.json) | 486.47 ms | 482.26 ms | 339.54 ms | 30.73% | 467 → 607 MiB |
| [Xeon 6973P-C](matched-2.json) | 471.31 ms | 463.67 ms | 395.62 ms | 16.17% | 467 → 609 MiB |

![Median wall time by build](../../../charts/compiler_pages.svg)

## Ryzen and the 1,000× target

The [earlier upstream Goose v2026.6 and Clang 23.1.5 build](../../2026-12-14/v2026.6-4/front.json) took 260.508 s. The first 12-round median of 254.84 ms gives 1,022× against that reference. Eleven builds cleared 260.508 ms. The [fresh upstream build](ryzen-upstream.json) on the same machine took 253.043 s with 1.57 other busy CPUs. Against that measurement, 1,000× requires 253.043 ms. Three of the first 12 builds met that threshold. The median missed by 1.80 ms.

We then ran 30 more rounds with the same binaries and cutoff. All three compiler medians rose. The new build beat Snapshot 96 in 28 of 30 rounds and the deferred experiment in 25, after beating both in all 12 initial rounds. The second median missed the fresh target by 11.30 ms (4.27% further time reduction needed). The 1,000× result did not repeat. Each upstream reference is one build, so the ratios have more uncertainty than the matched comparison between direct compilers.

The Ryzen host used `always` for transparent huge pages. All 16 logical CPUs were available to each build. We admitted 12 of 35 rounds in the first series and 30 of 34 in the second. Both covered every launch order equally. Median other busy CPUs for stable and new were 1.02 and 1.00 in the first series, then 1.04 and 1.12 in the second. Minor page faults fell from about 51,000 to 22,000 in both series. Ordered paired savings 3 through 10 of 12 span 7.05–11.60% and 10 through 21 of 30 span 6.69–9.69% (96.1% and 95.7% intervals for the median under independent sampling). Adjacent rounds can share noise.

## Four-vCPU guests

On the two 9V74 guests, Linux used `madvise`. The median number of minor page faults fell from about 134,620 to 19,752. Median system CPU time fell from 291 to 86 ms on the first guest and from 281 to 82 ms on the second. The new build also beat the separate [deferred saves experiment](deferred.patch) in every round, saving 30.59% and 30.67% within matched rounds. Deferred saves change emitted C and remain outside the production compiler.

### Same-guest comparison with upstream

The [EPYC 9V45](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50077158643/job/154387794375) and [Xeon 6973P-C](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50077158643/job/154392869641) each ran upstream Goose v2026.6 and Clang 23.1.8 on the same guest as the three direct compilers. Both guests had four vCPUs and used `madvise`. Together with the two 9V74 guests, the new compiler beat both controls in all 120 hosted rounds. Each guest admitted 30 out of 30 rounds at the 0.50 CPU cutoff.

| Four-vCPU guest | Upstream native | Snapshot 96 | Deferred saves | 512 KiB prefix | Further time reduction for 1,000× |
| --- | ---: | ---: | ---: | ---: | ---: |
| [EPYC 9V45](upstream.json) | 280.483 s | 577× | 582× | 826× | 17.39% |
| [Xeon 6973P-C](upstream-2.json) | 326.679 s | 693× | 705× | 826× | 17.43% |

These ratios compare end-to-end compile times for different output formats. Upstream produced a Linux executable and the direct driver produced portable Wasm64. The [reference script](reference.py) primed the Clang runtime with a small example, timed one upstream self-build, then verified the newly built compiler against the historical module digest. Each guest supplied one upstream build.

## Implementation and limits

The [bootstrap](../../../../selfhost/bootstrap.py) links a [region policy](../../../../selfhost/compiler_regions.c) into single-unit GNU/Linux x86-64 compilers. The frozen C, vendored runtime, atomic profile and generated programs stay unchanged. The pinned runtime has no region allocator callback. Two linker wrappers recognize its default private anonymous 2 GiB reservation with a 1 MiB guard and match the subsequent page advice by thread, address, length and operation.

The compiler reserves an extra 2 MiB of virtual space, then trims the ends so that the first full 2 MiB page starts 512 KiB into the usable region. Small stacks can stay on ordinary pages. Growing arrays can fault in larger pages earlier. The compiler advises the kernel with `MADV_HUGEPAGE` across the usable area. The guard stays inaccessible. Linux decides whether to supply huge pages. The timings measure alignment and advice together.

The policy checks the process and system huge-page settings once, when reserving the first default region. It skips promotion on machines with less than 1 GiB of physical memory, under visible cgroup v2 hard limits below 1 GiB, and when huge pages are disabled. The check assumes the standard cgroup mount. It cannot predict later memory pressure, account for other processes sharing the limit, or see limits outside a container’s namespace. Set `GOOSEW_HUGE_PAGES=0` before starting the compiler or daemon to retain the original behavior. If a larger mapping fails, the compiler retries at the original size. If advice fails, it requests the original policy. Smaller region retries and trimming pass through.

## Verification

* The [bootstrap report](bootstrap.json) confirms an exact profile match and identical C across generations. [Qualification](qualification.json) used Clang 23.1.5, GCC 16.2.1, Node 24.22.1 and V8 13.6.233.17-node.58. All 10,730 output comparisons matched Snapshot 96. The 11,719 default and 4,779 memory64 contracts had only the two and six recorded gaps. All 6,940 split-native contracts and 54 native checks passed. The [implementation also passed GitHub qualification](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50078761114). The [unit suite](unit-tests.log) passed 261 tests and skipped 20. The initial attempt lacked a worktree virtual environment and used Node 24.19.0 without JSPI. The complete rerun used the repository environment and pinned Node.
* [Allocation tests](../../../../tests/compiler_regions.c) check the guard, trim, release, smaller retries, opt-out and refusal of the larger reservation or huge-page advice. On Ryzen, three [self-builds per setting](limits.jsonl) produced identical output. Median peak RSS was 631 MiB normally, 558 MiB with the opt-out, 558 MiB under a 768 MiB cgroup limit with swap disabled and 485 MiB with process-wide huge pages disabled. Those checks ran under load and supply no wall times.
* [Ten examples](examples.jsonl) compiled six times per compiler with identical diagnostics and output. Median peak RSS rose from 20 to 35 MiB for sorting and from 20 to 32 MiB for functions. The other eight showed no change above the launcher’s memory floor. A future allocator could delay promotion until individual arrays grow. It would need growth tracking and new measurements of page promotion costs.

## Method and reproduction

[Snapshot 96](https://github.com/mewhhaha/goose-to-wasm/tree/9e480f6ddd2fcd5c683804dcc1f6b5230fbbb066) and the new build use the same Clang 23.1.5 toolchain, seed and profile. The deferred experiment uses its [own atomic profile](deferred-profile.json). Each driver compiles the [same frozen compiler and standard library](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) in a fresh process with the daemon off, a fresh output file and `-O2 --wasm-memory64 --wasm-max-pages 4194304 --target wasm-direct --jobs auto`. All attempts matched Wasm SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`.

The [harness](pairs.py) warms each compiler once. Every block of six accepted rounds covers every launch order. Before each round, a 350 ms preflight must pass the load cutoff. During each build the estimated number of other busy CPUs is system busy time including steal minus child CPU time, divided by elapsed time and rounded to two decimals. Every build must pass the cutoff of one eighth of available logical CPUs, capped at two. Hypervisor contention may be invisible. Savings are medians of 100 × (1 − new / baseline) within rounds. Wall times and peak RSS are medians per executable.

The [first hosted comparison](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50076163780) admitted 30 of 30 rounds per guest. In each workflow one initial EPYC 7763 guest could not launch the x86-64-v4 binaries and supplied no timings. Compatible replacements ran the comparisons unchanged. Earlier Ryzen probes used a [busy diagnostic](probe-loaded.json) and a [window without a qualifying round](probe-timeout.json). Neither contributes timing samples.

Use [the measured checkout](https://github.com/mewhhaha/goose-to-wasm/tree/6699d11850dfdf5867c9bc88b3b6d0413383c162) to reproduce these results. Later releases have different seeds. Run from the repository root with Clang 23 and matching llvm-profdata. The [rebuild script](rebuild.sh) needs a fresh output directory. Parallel retraining can change the deferred experiment’s profile. The archived trials include the measured executable hashes. The [hosted job](hosted.yml) records the commands used with those binaries.

```sh
b=bench/results/2026-12-17/compiler-pages
bash "$b/rebuild.sh" build/compare-pages
d=build/compare-pages
python3 "$b/pairs.py" "$d/local.json" marks="$d/marks" stable="$d/stable" production="$d/production" --rounds 12
python3 "$b/examples.py" "$d/stable" "$d/production"
python3 "$b/summarize.py" ryzen.json ryzen-confirm.json epyc-1.json epyc-2.json matched.json matched-2.json
```

For the [memory check](limits.py), run in a disposable directory containing the frozen `selfhost`, `stdlib` and `native` trees. Pass a mode (`normal`, `disabled`, `prctl` or `limited`) and the absolute compiler path. The limited run used `systemd-run --user --wait --pipe --same-dir -p MemoryMax=768M -p MemorySwapMax=0`.
