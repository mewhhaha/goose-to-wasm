# Snapshot 97 · Direct Wasm64 compilation · December 17, 2026

**The published [Linux v2026.6-8 compiler](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-8) reached 1,122× on the four-vCPU EPYC 7763 and 827× on the Xeon 6973P-C.** It beat v2026.6-7 in all 60 matched rounds. On EPYC, all 30 direct builds met the 1,000× target. On Xeon, none did.

The [v2026.6-8 source build](https://github.com/mewhhaha/goose-to-wasm/tree/946d307d255f8164ff39c0b22bab3820172539a2) reached 1,033× on the four-vCPU EPYC 9V74. It took a median 378.52 ms over 30 builds. Upstream Goose v2026.6 and Clang 23.1.8 took 390.95 s on the same guest. Twenty-four of the 30 builds cleared 1,000×. The other EPYC guest compiled the direct module 12.48 ms sooner but ran upstream nearly 98 seconds faster, giving 801×.

![Compilation speed by host](../../../charts/direct_release.svg)

## Source builds

The same [Snapshot 97 executable](base-boot.json) ran on each host. We compared it with two experiments that changed when the compiler copies the syntax tree and how Clang collects its profile. Each build used a matching atomic profile. Ratios in the last column use Snapshot 97.

| Host and matched rounds | Upstream native | Snapshot 97 | Overlap copy | IR profile | Snapshot 97 vs upstream |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Ryzen 7800X3D · 12](first.json) | [253.04 s](../compiler-pages/ryzen-upstream.json) | 274.86 ms | 275.64 ms | 274.27 ms | 921× |
| [EPYC 9V74 · 30](source-1.json) | [390.95 s](source-1-upstream.json) | 378.52 ms | 378.12 ms | 379.48 ms | 1,033× |
| [EPYC 9V45 · 30](source-2.json) | [293.13 s](source-2-upstream.json) | 366.04 ms | 362.15 ms | 362.30 ms | 801× |

The [Ryzen reference](../compiler-pages/ryzen-upstream.json) was a separate same-day build with Clang 23.1.5. We admitted 12 of 14 rounds. Median background occupancy for Snapshot 97 was 1.13 logical CPUs. Its 274.86 ms median would need to fall by 21.82 ms (7.94%) to reach 1,000×. The [earlier page-policy study](../compiler-pages/README.md) measured a different seed.

The [hosted source workflow](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50087884263) used the same local binaries as the Ryzen comparison. One EPYC 7763 guest lacked the x86-64-v4 support required by those binaries. It failed before warmup and produced no samples. The replacement ran the comparison unchanged. The [experiments](details.md) explain the synchronization tradeoff, instruction counts, memory costs and incomplete local runs. Neither experimental change is in the release.

## Published Linux builds

The [archive workflow](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50090054286) verified the SHA-256 of both release archives before extracting them. These binaries use the packaging runners' training profiles. The [downloaded Snapshot 97](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-8) and the source build above have different executable hashes.

| Host and matched rounds | Upstream native | v2026.6-7 | v2026.6-8 | Paired time saved | v2026.6-8 vs upstream |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Xeon 6973P-C · 30](archive-1.json) | [337.39 s](archive-1-upstream.json) | 488.65 ms | 407.75 ms | 16.58% | 827× |
| [EPYC 7763 · 30](archive-2.json) | [516.66 s](archive-2-upstream.json) | 647.78 ms | 460.33 ms | 29.00% | 1,122× |

For the median paired time saving, the 10th and 21st ordered observations span 15.22–17.37% on Xeon and 28.67–29.39% on EPYC. These intervals have 95.7% coverage under independent sampling. Adjacent runs can share noise. Peak RSS rose from 467 to 609 MiB on both machines. Minor faults fell from about 134,620 to 19,760. The [Linux page policy](../compiler-pages/README.md) can be disabled with `GOOSEW_HUGE_PAGES=0`.

Each guest admitted 30 of 30 rounds. Background occupancy during the [EPYC upstream build](archive-2-upstream.json) averaged 0.04 other busy CPUs. Its elapsed time was 516.66 s and its CPU time was 516.30 s. The direct driver took a median 460.33 ms on this guest. The Xeon completed both builds faster, with a larger relative advantage on upstream Goose.

## What the ratios measure

A fresh process reads the [frozen Goose compiler and standard library](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) and writes a new output file. Plain upstream Goose and Clang build a Linux x64 executable. The native goosew driver builds a portable Wasm64 module. These are end-to-end compile times for different output formats. The ratio says nothing about how fast the generated programs run.

The [upstream script](../compiler-pages/reference.py) primes the runtime with a small example and times one build per machine. It then verifies that the new executable can reproduce a known historical module. The [direct harness](../compiler-pages/pairs.py) disables the daemon and uses `-O2 --wasm-memory64 --wasm-max-pages 4194304 --target wasm-direct --jobs auto`. All direct outputs must match SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`.

After one warmup per binary, the harness randomizes complete blocks of launch orders. A 350 ms preflight and every build in the round must pass the load cutoff. That is two other busy logical CPUs on Ryzen and 0.5 on the guests. Median paired savings are calculated from 100 × (1 − new / previous) in each admitted round. A ratio divides the single upstream time by the direct median. Multiple direct rounds do not establish the variability of the upstream time. The 1,000× result is specific to the indicated host.

The [source workflow](hosted.yml) and [archive workflow](archives.yml) record the commands. Run the [summary checker](report.py) from a full checkout.

```sh
python3 bench/results/2026-12-17/snapshot-97/report.py first source-1 source-2 archive-1 archive-2
python3 bench/readme_charts.py --check
```
