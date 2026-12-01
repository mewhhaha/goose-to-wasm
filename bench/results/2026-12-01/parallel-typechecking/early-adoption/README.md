# Prepare Blot2 checkpoint adoption before demand

Both workers usually publish their packets well before the ordered checker
reaches them. This experiment uses that time to map populated packet
ranges and prepare writable pages in the coordinator's destination
arrays. It also brings the earlier sorted ownership choices and parallel
ID maps to the independent two-checkpoint path.

## Find the work between publication and adoption

Three baseline profiles at cut 9721 put the packets about 10–18 ms ahead
of demand. The first join takes about 13 ms and the second about 17 ms.
Each join does ownership matching, builds canonical IDs, and applies
changed and appended rows to the coordinator. The coordinator sees about
2,400 minor faults during the first join. The existing sender already
checks the 2,043 bodies that the serial checker would have run at these
two calls.
[Baseline profile](baseline.log.gz) · [Independent worker experiment](../independent-early-complete/README.md).

## Prepare the existing append destinations

Each coordinator helper polls one worker's readiness pipe without
consuming its marker. It uses the published packet ranges to fault in
the bytes that the encoder populated. Empty portions of the sharded
mapping are skipped. The helper also maps and populates the worker's
file-backed appends, which the ordered reader then adopts.

For output, the helper uses observed worker growth to bound the
anticipated suffix in the coordinator's existing virtual region.
It gives priority to the node and saved syntax arrays and limits
the advice to 32 MiB per ready packet. This can make addresses writable
before installation without advancing any live checker cursor. Actual
allocation order, ownership matching, diagnostics, expansion guards,
and packet acceptance still belong to the ordered path.

The ownership variant brings forward the [prior join plan](../merge-replay/README.md).
Workers sort their completed choices before signaling ownership.
The coordinator reuses accepted choices, maps independent domains
concurrently and omits scratch maps and the diagnostic hash scan.
The existing ordered alias and conflict checks stay in place.
[Preparation audit](prep-smoke.json) · [Combined audit](combined-smoke.json).

## Measure the preparation and mapping work

Seven rotating profile rounds use frozen Blot2 and stdlib, Clang
23.1.5 `-O2`, direct Wasm64 `-O0 --jobs 8`, and CPUs 0–7 of
the Ryzen 7 7800X3D. There is no compiler cache or Wasm runtime.
All 63 outputs match and every parallel run installs both packets.

| Arm | First join median | Second join median | Paired change through second return vs existing installer |
| --- | ---: | ---: | ---: |
| Existing installer | 12.36 ms | 16.77 ms | |
| Input preparation | 12.52 ms | 16.15 ms | +1.01 ms |
| Output preparation | 12.28 ms | 16.02 ms | −2.53 ms |
| Input and output preparation | 13.05 ms | 16.35 ms | −4.11 ms |
| Ownership maps | 11.49 ms | 14.38 ms | −5.74 ms |
| Preparation and ownership maps | 11.72 ms | 13.91 ms | −3.93 ms |

The combined arm reduces the coordinator's median minor faults from
2,385 to 1,544 at the first join and from 1,966 to 1,067 at the second.
These are measurements of the coordinator thread. The helpers also do
page work during the prefix. Their median preparation times are 2.46 and
1.31 ms, with 0.01 and 0.02 ms median wait at the joins. The combined
return-window interval against the existing installer is −8.91 to
−1.66 ms. The mapping-only interval is −9.77 to −2.69 ms.
[Phase runs](phases.json) · [Paired phase summary](phases-summary.json).

Relative to ordinary checking in the same executable, the complete
checker phase, excluding lifetime analysis, is 6.60 ms faster at the
paired median with the ownership maps and 9.18 ms faster with the
combined preparation. The resampled intervals are −22.09 to −2.13 ms
and −16.82 to −3.72 ms. The lifetime phase is much longer and varies
more between runs. Its paired interval for the combined arm against
the same control is −12.76 to +51.07 ms.

## Screen the cold build

The 13-round plain screen rotates both ordinary binaries, both
existing installers, and the candidates. The pipeline arm adds
[asynchronous launch and release](../shared-launch-storage/README.md)
to the combined adoption path. All 91 outputs match. Every worker
run installs both packets.

| Arm | Wall median | Paired change against ordinary in the same binary | Wins of 13 |
| --- | ---: | ---: | ---: |
| Previous ordinary executable | 1,531.92 ms | −0.78 ms | 7 |
| Ordinary in the candidate executable | 1,554.38 ms | | |
| Existing installer in the candidate | 1,557.73 ms | +18.87 ms | 5 |
| Previous executable's installer | 1,532.49 ms | −0.77 ms | 8 |
| Ownership maps | 1,534.71 ms | −30.72 ms | 9 |
| Preparation and ownership maps | 1,522.95 ms | −23.15 ms | 11 |
| Preparation, ownership maps, and asynchronous launch | 1,524.31 ms | +13.02 ms | 6 |

The combined arm is −23.15 ms at the paired median against ordinary
checking in the same binary, with a resampled interval of −85.18 to
−12.96 ms. Against the previous ordinary executable its paired
median is −24.32 ms and its interval is −69.99 to +7.08 ms. The
confirmation below repeats only the combined arm and the two
ordinary controls.
[Cold screen](cold-screen.json) · [Screen summary](cold-screen-summary.json) ·
[Asynchronous launch audit](pipeline-smoke.json).

## Repeat the cold build

The independent 27-round repeat retains every run. The combined
arm wins 18 of 27 comparisons against ordinary checking in the
same binary. It wins 12 of 27 against the previous ordinary
executable. All 81 outputs match and all 27 worker runs install both
checkpoints.

| Control for the combined arm | Paired median change | Resampled median interval |
| --- | ---: | ---: |
| Ordinary in the same binary | −14.90 ms | −27.69 to +7.00 ms |
| Previous ordinary executable | +8.89 ms | −20.14 to +12.95 ms |

The two plain timing series leave a repeatable cold speedup
unproven. The shorter checker phase remains the verified gain.
[Cold repeat](confirmed-cold.json) · [Paired repeat summary](confirmed-cold-summary.json).

## Repeat the phase attribution

Nine further instrumented rounds repeat the combined arm against
both ordinary executables. Against the previous executable, the
paired improvement through the two returns is **12.96 ms** and the
improvement in pure checking is **13.31 ms**. Their resampled
intervals are −19.52 to −8.39 ms and −30.90 to −1.14 ms. Against
ordinary checking in the same binary, pure checking is **14.87 ms**
faster, with an interval of −21.40 to −5.11 ms.

The previous executable's lifetime phase differs by +4.50 ms at
the paired median, with a much wider interval of −51.22 to
+33.26 ms. A separate three-round mapping diagnostic compares
logical bytes, resident pages and huge pages after the second
return. The node, type, symbol, effect-list and return-root-list
medians match after restoration. Saved syntax has 4 MiB more
resident memory and huge-page coverage in the prepared arm.
The mapping diagnostic does not establish a downstream cost
from that extra memory.
[Follow-up profiles](followup-phases.json) · [Paired follow-up](followup-phases-summary.json) ·
[Mapping diagnostic](data-pages.log.gz).

## Verify both ordered returns

The ordered audit compares 39 tables at the first return and 37 at
the second. The mixed audit installs the first packet and compares
the second with ordinary checking. The two ordinary audits check
730 and 1,313 body entries respectively. Six actual installs
reproduce checked IR, Wasm, and warnings at 1, 4 and 8 jobs.
[Ordered and installation proof](proof.json) · [Proof trace](proof.log.gz).

A required page missing at the first join rejects both results. A
missing page at the second join rejects only that result. Both paths
produce the exact ordinary Wasm and warnings. At the expansion
limit of 12,617, only the first result installs. The second rejection
produces the same error status and diagnostic bytes as ordinary
checking. With experiment flags disabled, all 10,061 corpus output
and diagnostic comparisons match the previous executable.
[First rejection](first-fallback.log.gz) · [Second rejection](second-fallback.log.gz) ·
[Expansion guard](budget-check.json) · [Ordinary equivalence](ordinary-equivalence.json).

## Choose the next work

The sorted maps and preparation can be enabled on this experiment's
existing two live joins. The measured pure-check reduction is about
9 to 15 ms against the same executable. Input preparation alone
saves little through the joins, and adding asynchronous launch has
a weaker cold result in the screen.

A larger path should use the measured packet lead for canonical
preparation by body, so the ordered join consumes a local checked
result and a much smaller set of unresolved allocation decisions.
The present joins still spend about 12 and 14 ms apiece in the
combined profiles. Those intervals include work that needs the
coordinator's final state, so their sum is an upper bound on the
benefit of moving work earlier. A larger independent slice offers
more room for gains, but needs new dependency and ordered
specialization checks. The saved-syntax mapping diagnostic does not
justify altering lifetime analysis to compensate for the cold result.

## Reproduce

Generate `release.c`, `goosew-release`, and `measure-release.py`
using the [previous release build](../shared-launch-storage/README.md).
Use that report's frozen source, standard library, affinity, and
two-checkpoint flags. With `tmp` set to the build directory and
`experiment` set to this directory, generate the candidate.

```sh
python3 "$experiment/adoption.py" "$tmp/release.c" "$tmp/adoption.c"
python3 "$experiment/runner.py" "$tmp/measure-release.py" "$tmp/measure-adoption.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/adoption.c" -lm -ldl -pthread \
  -o "$tmp/goosew-adoption"
```

The generated C SHA-256 begins with `4064b1aa7593` and the executable
digest with `fbae77004eaa`. Use the independent guarded page plan and
`--stream-snapshot file --first-join writers --restore-prepare-pages full`.

- For the phase screen, pass `--compare-adoption input
  --compare-adoption output --compare-adoption both --compare-adoption
  maps --compare-adoption combined --baseline-compiler "$tmp/goosew-release"
  --profile-parts --serial-spans --prefix-trace --rounds 7 --no-proof`.
- For the first cold screen, run 13 plain rounds with
  `--compare-adoption maps --compare-adoption combined --compare-adoption
  pipeline --baseline-compiler "$tmp/goosew-release" --no-proof`.
  For the repeat, run 27 plain rounds with `--compare-adoption combined
  --confirm-adoption --baseline-compiler "$tmp/goosew-release" --no-proof`.
- For the proof matrix, add `--adoption both --two-join-plan --rounds 0
  --plain-output`. For the earlier launch audit add
  `--async-snapshot --async-release --only trial` and omit the round
  count.
- For the same rejection checks, use the two [prior missing-page
  plans](../shared-launch-storage/README.md#reproduce) with
  `--adoption both --two-join-plan` and omit terminal page repair.
  The budget comparison uses `--expansion-limit 12617 --rounds 1
  --plain-output --no-proof` on the complete independent page plan.

For the attribution follow-up use the confirmation arms with
`--phase-stats --serial-spans --prefix-trace --profile-parts --rounds 9`
and omit `--plain-output`. The mapping diagnostic instead uses
`--phase-stats --serial-spans --data-pages --rounds 3`.
