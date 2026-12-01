# Prepare and reuse one image for two Blot2 checker workers

The independent `initOpen` and `complete` workers now share one
snapshot whose file is prepared before parsing. Together the two
installations replace 2,043 ordered body checks. Preparing the file
shortens staging. The first matched cold comparison leaves the
end-to-end gain uncertain.

## Keep the live snapshot at the ordered cut

The [independent launch](../../../2026-12-01/parallel-typechecking/independent-early-complete/README.md)
at call 9721 already checks both bodies from one guarded copy. It
provides the late root lists under the original ordered contract.
The new helper reads the geometry from the existing frozen Blot2
plan and allocates its file pages before parsing. Each table gets
one fixed extent in the file. The runtime can select different
huge-page windows without changing that table-relative offset.

At launch, the coordinator matches the table lengths, copies the
live bytes into the already allocated pages, and reapplies the
ordinary worker-view guards. Only that live copy supplies input
to checking. An unavailable prepared file uses ordinary staging.
The file contains 94.09 MB of requested pages. The eight-job arm
usually copies about 64 MB. Which windows it copies can vary with
the actual allocations. [Preparation](prime.c) · [First run](smoke.json).

## Measure the shared preparation

The phase screen rotates four arms nine times in one Clang 23.1.5
`-O2` executable. It uses frozen Blot2 and stdlib inputs and CPUs
0–7 of a Ryzen 7 7800X3D. Cold builds emit direct Wasm64 at
`-O0 --jobs 8`, with no compiler cache or Wasm runtime. All 27
worker runs install both checkpoints and match the pinned output
and diagnostic hashes.

| Arm | Prepare before launch | Stage at launch | Paired time through second return vs ordinary |
| --- | ---: | ---: | ---: |
| Ordinary checker | | | |
| Existing copied image | | 8.48 ms | −6.73 ms |
| Allocate file ranges early | 21.94 ms | 7.43 ms | −4.12 ms |
| Touch file pages early | 45.00 ms | 7.00 ms | −7.53 ms |

The touched-file arm reduces pure checking by 7.91 ms at the paired
median against ordinary checking. The resampled interval is −25.19
to −2.20 ms. The same arm beats the previous copied image by much
less through the second return. The eight-job file allocation arm
typically joins its preparation thread in about 10 µs.
[Phase runs](phase.json) · [Paired analysis](phase-summary.json).

A separate 31-pair cold series compares early file allocation
with ordinary checking. Its wall medians are 1,636.10 and 1,639.50 ms
for the ordinary and worker configurations. The worker wins 16 pairs
and its paired median change is −1.88 ms, with a resampled interval
from −24.34 to +15.44 ms. It installs both results and reproduces the
Wasm and warnings in all 31 runs.
A repeat under more host contention gives −19.00 ms at the paired
median, with a resampled interval from −63.57 to +16.79 ms and
19 wins in 31 pairs. The run used another build of the file allocation
arm. Its packet helper stayed disabled in this configuration, as
confirmed by the trace. Both series leave the cold gain uncertain.
[Cold runs](cold.json) · [Paired analysis](cold-summary.json) ·
[Repeat](cold-repeat.json) · [Repeat analysis](cold-repeat-summary.json).

## Warm both result packets

Each worker publishes a packet with references to its shared
append ranges. Once its readiness pipe becomes readable, a coordinator
helper populates the packet and append mappings the installer will
use. Each packet has its own helper and view. The consumer joins
that helper before draining the readiness signal. A cancel pipe
allows rejection of the first worker while the other one is still
waiting for its root receipt.

The initial warmer assumed one gap between data ranges. The
first trial passed both ordered audits. The warmer detected the
unexpected layout and skipped preparation. The corrected encoder
records the occupied prefixes of all the writer's stripes. The
helper now opens only those pages and the shared append ranges.
The audit requires both warm events as well as exact state.
[Packet helper](warm.c) · [Initial layout probe](first-warm-attempt.log.gz) ·
[Corrected audit](stripes-smoke.log.gz).

About six thousand page visits per packet take about 0.90 ms on
each helper. The coordinator joins the helpers in 6 and 14 µs at
the respective medians. Seven rotating rounds compare packet warming
and early allocation in the same executable. The combined arm
beats ordinary checking by 4.74 ms through the second return.
Relative to early file allocation alone, warming changes that
window by −0.39 ms with an interval of −6.18 to +3.19 ms.
The first and second joins individually change by −0.18 and
−0.06 ms at the paired medians. The measured join saving is small.
[Phase comparison](stripes-phase.json) · [Paired analysis](stripes-phase-summary.json).

The 25-pair cold comparison of early page touching and packet
warming gives a paired median of +0.32 ms, with a resampled interval
of −17.30 to +14.57 ms. The two wall medians are 1,597.98 ms
ordinary and 1,599.37 ms with the workers. Both checkpoints install
and every output and warning hash matches. The worker wins 12 pairs.
[Cold comparison](stripes-cold.json) · [Paired analysis](stripes-cold-summary.json).

## Verify ordered state and fallback

All six actual installations match exact checked IR, Wasm, and
the four Blot2 warnings at one, four, and eight jobs. Six ordered
trials compare 39 and 37 Wasm tables at the first and second join,
or 40 and 38 IR tables, with zero differences. A separate mixed
run installs `initOpen` before auditing `complete`.

Removing pages from the first worker's node ranges makes both
workers reject. The older streamed page plan permits `initOpen`
and rejects `complete`. Both fallback runs cancel their pending
packet helpers and produce exact output and diagnostics. With
the experiment disabled, 10,061 corpus output and diagnostic
comparisons match the previous executable.
[Output and state matrix](proof.json) · [Mixed audit](audit-second.json) ·
[First rejection](guard-first.log.gz) · [Second rejection](guard-second.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Size a combined launch

Replaying the three available serial traces with the measured
`compile`, `initOpen`, and `complete` packet readiness and merge
costs explains why those wins cannot simply add. Installing
`compile` advances the later demand. If the two later workers
finish on the existing schedule, the coordinator must wait for them.
The median modeled gain through `complete` is 10.09 ms for
all three versus 11.59 ms for the later pair alone. In individual
traces, the combined schedule waits 5.6–9.2 ms for the first
later result and about 3.5 ms for the second.

Giving both of the later packets 10 ms more lead increases the modeled
gain to 20.09 ms. Giving them 20 ms more lead eliminates both waits
and brings it to 21.65 ms. The model uses per-arm phase medians,
holds other elapsed times fixed, and adds the launch overheads.
It does not include additional interference among three workers
or model lifetime analysis and emission. These are scheduling
estimates rather than cold timings.
[Schedule model](schedule.json) · [Serial traces](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md).

The recorded eight-job stage is now about 7 ms, which bounds the
remaining gain from removing the copy alone. On the larger path,
the scheduler needs to start useful subgroups while another body
still produces their dependencies. The [earliest pair launch](../../../2026-12-01/parallel-typechecking/early-two-checkpoints/README.md)
at call 10092 reaches a root read about 84 ms before its ordered
producer publishes and sees further root and effect differences. An intermediate cut or a
worker that suspends only the affected subgroup needs a live read
contract for those roots. That work has a higher possible return
than another reduction in file allocation. The existing serial
traces place `validateModuleBodies` 11.6–12.5 ms before the current
launch. If the packets retained that lead, the simulated combined
gain would be 21.65 ms at the median. That call is a concrete cut
to test for root and effect readiness.

## Reproduce

Generate `release.c` and `measure-release.py` from the
[shared launch experiment](../../../2026-12-01/parallel-typechecking/shared-launch-storage/README.md).
Set `probe` to this report and `tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/release.c" "$tmp/pair.c"
python3 "$probe/warm.py" "$tmp/pair.c" "$tmp/warmed-stripes.c"
python3 "$probe/runner.py" "$tmp/measure-release.py" "$tmp/measure.py"
for source in pair warmed-stripes; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated `pair.c` and `warmed-stripes.c` digests begin with
`0e025065cd6aa` and `95900dae25a33`. The inputs, affinity and
base options are those of the previous release benchmark. Use
`--dual --expansion-ledger --root-audit` and the same root-input
and root-scope parameters. Add `--stream-snapshot file --stream-plan
dual-pages.txt --first-join writers --restore-prepare-pages full`,
using the independent-worker report's dual plan.

- Use `--compare-pair-images fallocate touch --profile-parts --serial-spans
  --prefix-trace --rounds 9 --no-proof` for the early preparation screen.
- Use `--pair-image fallocate --rounds 31 --no-proof --plain-output`
  for a cold series on the prepared image.
- Use `--compare-pair-warm --profile-parts --serial-spans --prefix-trace
  --rounds 7 --no-proof` with `goosew-warmed-stripes` for the warming
  phase screen. Use `--pair-image touch --pair-warm --rounds 25
  --no-proof --plain-output` for its cold series.
- For proof, add `--pair-image touch --pair-warm --plain-output`.
  Run `--only install` and `--only trial` with each `--only-jobs`
  and `--output-kind` setting. Use `--only audit-second` for
  the mixed install and audit case.
- Use the incomplete plans from the shared launch experiment.
  For first rejection pass its `without-node-reads.txt` as
  `--stream-plan` with `--expect-sparse-reject`. For second rejection
  use the earlier streamed worker's `stream-pages.txt` with
  `--expect-second-guard-reject`.
- Pass each comparison JSON to `summarize.py`. Run
  `schedule.py TRACE_DIRECTORY PROJECTED_SINGLE_SUMMARY PAIR_PHASE_SUMMARY`
  for the combined replay, with `trace-*.tsv.gz` from the relocation
  directory and the preceding single-worker phase summary.
