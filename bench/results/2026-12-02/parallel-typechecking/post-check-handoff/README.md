# Trace lifetime analysis after four live checker results

The delayed snapshot arm saves **17.48 ms** across parsing and type
checking at the paired median in a fresh nine-round series. The
resampled interval is 2.40 to 25.25 ms saved, with eight wins. Cold
wall time is 18.06 ms faster at the paired median. Its interval spans
45.22 ms faster to 42.23 ms slower. All 36 processes reproduce the
pinned Wasm and warning stream. Both worker arms install all four
results in every round. The underlying [delayed snapshot probe](../snapshot-copy/README.md)
already verifies checked IR and the specialization order.
[Matched phase rounds](post-check-phase-control.json).

## What lifetime analysis receives

The checker normally releases its work arrays before starting lifetime
analysis. The handoff probe reads the actual program tables and scope
columns at that boundary, once per build. In two rotating diagnostic
rounds, the recorded byte digests match for nodes, types, symbols, all
three node-extra tables, type holds, scope parents, depths and
functions, and pool references. Only the checker’s type-property
memo differs. That table is filled on demand by the type checker.
The lifetime source has no reader of it. All eight compiles match
Wasm and warnings.
[Input digests and mappings](post-check-handoff-inputs.log.gz).

The direct node-extra index loses 6 MiB of anonymous huge pages in
both worker arms in these rounds. Node coverage varies by run. The
delayed arm has 34 and 88 MiB at the lifetime boundary. Ordered
checking has 64 and 70 MiB. A separate mapping sample reaches
96 MiB in the delayed arm and 98 MiB in the ordered arm. These
are VMA-level counts from Linux `smaps`. The mapping and digest
probes are separate from the elapsed-time measurements.
[Later mapping sample](post-check-promotion-inputs.log.gz).

## Where the extra faults occur

Each of the 28 profiled builds uses one lifetime attempt, with five
discovery rounds and one validation pass. The main thread sees a
median of 30,067 minor faults in the delayed arm and 21,671 in the
ordered arm. The duplicate ordered arm's median is 21,920. Receiver
and allocator behavior within the phase can vary with host pressure.
Per-thread CPU and wall time in this series fluctuate substantially.

| Lifetime stage | Ordered median faults | Delayed median faults |
| --- | ---: | ---: |
| Prepare nodes | 2,535 | 2,536 |
| Prepare bodies | 1,773 | 2,190 |
| Discover | 13,152 | 17,610 |
| Validate | 1,331 | 4,170 |
| Export provenance | 2 | 827 |

Two additional rounds sample the faulting instruction and address
with Linux software perf events. In the lower-fault round, the
delayed arm adds 2,537 faults in the native `life_effect` code
during discovery and 1,830 during validation. Its `life_cell`
code takes 1,464 faults in discovery versus 543 in the two ordered
arms. Allocating or writing the held-walk memo inside
`life_held_into` accounts for 699 validation faults. The
provenance exporter accounts for 827 faults, including its stores
to the symbol table. The other sampled round sees more faults in
both ordered and worker builds and shows the same worker-specific
validation sites. Perf sampling and symbol attribution use extra
instrumentation and serve as diagnostics.
[Phase profile](post-check-handoff-phases.log.gz) ·
[Sample inventory](fault-summary.json).

## Promote program pages at the handoff

The first intervention requests huge pages for the direct node-extra
index after the type checker returns. The wider arm also covers the
checked nodes, types, and symbols. The request uses full 2 MiB windows
inside each live buffer. In a separate mapping check the small arm
adds 4 MiB of huge pages in the node-extra index and the wide arm
reaches 100 MiB of huge pages for nodes.

The seven-round fault screen spends a median 0.96 ms on the
small request and 1.71 ms on the wide request. The median lifetime
fault counts are 30,326 and 29,657, alongside 30,320 in the
delayed arm without promotion. The wide arm reduces provenance
export faults from 827 to 419 and validation stays at about 4,170.
This only reaches a small portion of the extra faults. The host
ran other CPU work during this series, including a separate diagnostic
capture. Every build matches output and warnings. The page promotions
remain benchmark options.
[Promotion screen](post-check-promotion-phases.json) ·
[Promotion trace](post-check-promotion-phases.log.gz).

## Reset previously used scratch pages

The next probe discards backing pages for three empty native region
slots at the start of the lifetime attempt. It checks the current
watermark, capacity, and recorded high-water mark before issuing
`MADV_DONTNEED`. No live rows fall in the discarded range. The
median reset takes 1.45 ms. The delayed arm's median coordinator
fault count falls from 29,926 to 28,975. Validation falls from
4,170 to 3,476. Median provenance export faults stay at 827.
The resampled cold interval against ordered checking spans
158.94 ms faster to 54.04 ms slower. All 28 outputs and warnings
match, and both worker arms install all four results.
[Scratch reset rounds](post-check-scratch-phases.json).

Review against the pinned native C identifies the three reset
slots as the cells, held-walk memo, and failure list. The original
trace mislabeled the failure list as effects. The effects array
uses the following slot. The frame slot did not meet the minimum
retired byte count. In the single separate fault capture, the
reset incurs 704 more coordinator faults than the delayed control.
Discarding pages and faulting them back is sensitive to the pages
the kernel makes available at the time.
[Scratch reset capture](post-check-scratch-inputs.log.gz) ·
[Corrected attribution](scratch-fault-summary.json).

## Give the lifetime pass dedicated regions

The fresh-region probe adds four native slots and chooses them
only for cells, frames, the held-walk memo, and effects. The lifetime
attempt saves and restores their watermarks, including its fallback
paths. The checker workers never use these slots. The first attempt
starts with no mappings there. The added slots can reserve up to
8 GiB of virtual address space when all four are used. The four
array lengths at the end of the sampled attempt account for
36.3 MiB. The experiment does not measure added peak RSS.
[Native instrumentation](instrument.py) · [Array measurements](post-check-fresh-inputs.log.gz).

In the sampled comparison, the dedicated effects region sees 777
faults, down from 3,600 in the reused region. That accounts for
most of the change from 29,539 to 27,328 total coordinator faults.
The ordinary attempts in that round differ by 3,743 faults from
each other. The seven-round profile puts the fresh arm at 27,435
faults and the delayed control at 30,941. Validation goes from
4,170 to 2,418 faults. Ordered checking still has the fewest at
1,331. The median front-end saving against ordered checking is
19.20 ms with a resampled interval of 12.75 to 21.06 ms saved.
The paired wall change is 57.23 ms faster, with an interval of
124.01 ms faster to 9.57 ms slower. All 28 outputs match and all
14 worker builds install four results.
[Fresh-region profile](post-check-fresh-phases.json) ·
[Sampled fault comparison](fresh-fault-summary.json).

## Check cold elapsed time and outputs

The independent series rotates four arms for 17 rounds without phase
or fault instrumentation enabled. All 68 builds match Wasm and
warnings. The two worker arms install all four results every time.

| Arm | Wall median | Paired wall change vs ordered | Resampled interval |
| --- | ---: | ---: | ---: |
| Ordered | 1,760.92 ms | | |
| Duplicate ordered | 1,756.16 ms | +13.35 ms | −59.77 to +69.73 ms |
| Delayed image | 1,795.65 ms | −12.58 ms | −34.21 to +86.48 ms |
| Delayed image and dedicated scratch | 1,791.77 ms | +25.72 ms | −33.12 to +83.84 ms |

Dedicated scratch wins six pairs against ordered checking. Against
the delayed control it is 9.87 ms slower at the paired median,
with an interval of −38.70 to +48.35 ms. The duplicate ordered
comparison shows substantial cold variation. The reduced fault
count does not establish a repeatable wall-time gain.
[Plain cold series](post-check-fresh-cold.json).

Both Wasm and checked IR reproduce the pinned bytes and warnings
at 1, 4 and 8 jobs. Each of the six output checks accepts all four
packets with the expected ordered specialization total.
[1-job IR](post-check-fresh-proof-1-ir.json) ·
[1-job Wasm](post-check-fresh-proof-1-wasm.json) ·
[4-job IR](post-check-fresh-proof-4-ir.json) ·
[4-job Wasm](post-check-fresh-proof-4-wasm.json) ·
[8-job IR](post-check-fresh-proof-8-ir.json) ·
[8-job Wasm](post-check-fresh-proof-8-wasm.json).

## Remaining work

The measured front-end savings demonstrate useful overlap across
the four bodies. The dedicated-region probe also removes most
faults in the effects array. Restricting the fresh allocation to that
array could target the same faults with one of four native slots.
The speedup from that smaller change remains unmeasured.

The architectural opportunity is to let independent bodies use
immutable declarations and worker-local node and effect rows.
Publishing ordered results from disjoint storage can avoid the
snapshot copies and keep the coordinator's allocation history out
of worker execution. It also makes it possible to give workers
more than these four bodies per launch. This needs new interfaces
for body-local bindings, ordered specialization requests, and
relocation. The gain for that architecture is unmeasured.

The [source checker follow-up](../private-body-results/README.md)
uses immutable syntax and private results for the portable
prefixes and suspended calls. Its rejection trace measures the
call and binding limitations that keep larger bodies out of that path.

## Reproduce

Use the frozen Blot2 and stdlib inputs, launcher, node-only plan,
and `snapshot-delay.c` from the
[delayed snapshot probe](../snapshot-copy/README.md#reproduce).
The input native C has SHA-256
`9e9d4b04350a1282301c2fb4755ee46b3bd493c7d5930d3c6a46e88589c786d4`.
Set `study` to this report and `tmp` to scratch storage.

```sh
for stage in handoff promotion scratch fresh; do
    python3 "$study/instrument.py" "$tmp/snapshot-delay.c" "$tmp/$stage.c" --stage "$stage"
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-dispatch-post-$stage"
done
python3 "$study/runner.py" "$tmp/measure-snapshot-delay.py" "$tmp/measure-handoff.py"
clang-23 -std=gnu11 -O2 -Wall -Wextra -Werror -fPIC -shared \
    "$study/fault-sampler.c" -o "$tmp/fault-sampler.so"
```

Compiler builds use Clang 23.1.5. The generated C hashes begin
`3c0a3d70085e`, `f6f725d9033a`, `698eaca65af8`, and
`b314a9e8d992`, in stage order. Runs use the Ryzen 7 7800X3D on
CPUs 0–7, and cold direct Wasm64 `-O0 --jobs 8`. The output is
compiler-generated Wasm. There is no wtime or Wasm execution.

Use the delayed comparison arguments with the newly generated runner.
Use `--phase-stats --snapshot-reverse` for phase rounds.

- Use the original delayed compiler for the nine-round control.
- For the two handoff input rounds set `GOOSE_POSTCHECK_LAYOUT=1`
  and `GOOSE_POSTCHECK_DIGEST=1`. For the seven handoff profile
  rounds set `GOOSE_POSTCHECK_PROFILE=1` instead.
- For the promotion stage add `--promote-handoff`. For the
  reset and fresh stages use `--scratch-handoff reset` and
  `--scratch-handoff fresh`, respectively. Keep the corresponding
  executable with each runner setting.
- For the plain cold series use the fresh stage and omit
  `--phase-stats`, `--snapshot-reverse`, and the profile environment
  options. Run 17 rounds. For the output matrix add
  `GOOSE_POSTCHECK_SCRATCH_FRESH=1` to the delayed image's
  [existing output checks](../snapshot-copy/README.md#reproduce).
- For the fault captures set `GOOSE_POSTCHECK_PROFILE=1`,
  `LD_PRELOAD` to the sampler, and `GOOSE_POSTCHECK_FAULT_DIR` to
  an empty directory. Use two rounds for the handoff stage and
  one round for scratch or fresh. For the latter stages also set
  `GOOSE_POSTCHECK_SCRATCH_LAYOUT=1`. Run
  `fault-summary.py COMPILER REPORT SAMPLES`, adding
  `--reset-capture` for the scratch stage.
- Run `summary.py REPORT...` with each JSON report and its
  matching gzip trace adjacent to it.
