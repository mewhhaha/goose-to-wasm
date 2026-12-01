# Check real Blot2 bodies concurrently before demand

Launching a separate checker at `mainEntry` gives
`validateMemberRequirements` about **56 ms** before the ordinary
checker enters it. The whole worker check still finishes a median
**16.3 ms after demand**. Smaller matching groups inside it finish
earlier. Their typed writes identify useful candidates, and their
effect lists show why the existing installer rejects those candidates.
[Matched runs](timed.json) · [Paired analysis](summary.json).

## Find a usable start

The [earlier continuation](../check-engine-continuation/README.md)
suspended the same checker across ordered calls. This probe uses a
forked image so that the coordinator and worker check concurrently.
The coordinator continues ordinary checking and produces every output
in this report. Each run starts a fresh compiler process on frozen
Blot2 and stdlib. Timed runs use the same Clang 23.1.5 `-O2` binary,
direct Wasm64 `-O0 --jobs 8`, CPUs 0–7 of the Ryzen 7 7800X3D, and
no compiler cache or Wasm runtime.

Three cuts during signature checking give the worker more lead but
produce 3,787 diagnostics in each attempted check. Three later cuts
give zero worker diagnostics. The `mainEntry` cut is the earliest of
these, and the worker visits 1,768 need frames compared with 837 for
the ordered result. [First cuts](discovery.json) ·
[Separate trace repeat](repeated-trace.json).

In nine rotating rounds, using the inherited mappings adds 2.70 ms
at the paired cold median against ordinary compilation. The
resampled interval is −87.93 to +82.68 ms. Splitting the worker's
large inherited page mappings lowers median worker system time
from 21.87 to 19.25 ms. The full result then arrives 17.71 ms after
demand and the cold difference is +32.64 ms at the paired median.
The split result arrives later at the median in this run.
These are shadow runs with both checks present.

All 27 cold runs match Wasm64 and the four ordinary warnings.
All 12 output comparisons match checked IR, Wasm64 and warnings
at 1, 4 and 8 jobs. Each of the six worker cases in that matrix
records a successful parallel check and zero worker diagnostics.
[Output proof](output-proof.json).

## Measure the available inner work

The repeated trace matches unique body identities and nested check
order. It uses inherited function IDs or a structural specialization
key, then advances each subsequent ordered deadline by the savings
already counted. At an illustrative cost of 0.1 ms per adopted group,
the three `mainEntry` rounds leave **14.71–18.39 ms** of modeled
checking time to displace. This assumes a completed body can
publish its result immediately. Installation also requires verifying the typed-state inputs.
[Readiness model](readiness.py) · [Per-round estimates](repeated-readiness.json).

The largest groups include `providerBlock`, `inferScheduledGlobal`
and `lambdaExpression`. Capturing each group exposes the gap between
structural identity and typed state.

| Body | Identical inherited node preimages | Ordered effects added | Worker effects added |
| --- | ---: | ---: | ---: |
| `providerBlock` | 9,713 | 3,003 | 2,975 |
| `inferScheduledGlobal` | 3,118 | 1,692 | 1,652 |
| `lambdaExpression` | 4,338 | 697 | 685 |

The three pairs have the same appended node, type, symbol and
specialization counts. Their effects and integer scratch counts
differ. The word-level comparison finds effects on the inherited
storage roots `associated_map_slots` and `instance_words` on the
ordered path without the corresponding effect on the worker.
Those are real differences in the recorded state. The existing
replay planner rejects all three bodies on their allocation
shapes and table contents.
[Raw paired footprints](footprints.tar.gz) ·
[Table and effect differences](normalized-footprints.json) ·
[Resolved storage roots](effect-roots.json) · [Replay rejection](rejected-plans.json) ·
[Capture proof](capture-proof.json).

## Launch a smaller body closer to demand

The direct calls at the entry to `expressionValue` give two
worker targets enough time to finish before their ordered calls.
Three trace rounds put `providerBlock` 2.92–5.22 ms ahead and
`inferScheduledGlobal` 7.67–11.55 ms ahead. The direct checks start in a different call context and create
far more specializations. The captured `providerBlock`
adds 55 rows against nine in order. `inferScheduledGlobal` adds
127 against 24. The 0.1 ms readiness model finds at most 1.34 ms
of reusable groups in either direct check.
[Nested timing](nested-timing-244625.json) ·
[Second target](nested-timing-286275.json) ·
[Nested footprints](nested-footprints.tar.gz) · [Readiness](nested-readiness.json).

The smaller next test is to carry the current effect and root
inputs into the existing long-lived `validateMemberRequirements`
worker at a single matched body. The observed 14.71–18.39 ms
requires both cheap publication and correct state exchange across
many groups. Root validation at one early body can show what
that exchange costs. A larger architecture would let private
workers share finished specialization results as they become
available, with explicit effect dependencies and ordered ID
allocation. That addresses both the doubled frame count at
`mainEntry` and the repeated specializations in the direct checks.

## Reproduce

Build the generated continuation C from the
[previous report](../check-engine-continuation/README.md#reproduce).
Its SHA-256 begins `a7ec835bcbac`. Run `build.py` with that C
and an output path. Use Clang 23.1.5 with
`-D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread`
and link `-lm -ldl`. The current generated C SHA-256 begins
`adc1f4c8c4d5`.

For the first cuts, apply `first-cut.patch` to a scratch copy of
`engine-lane.c` beside `build.py`. Use `repeat-cut.patch` instead
for the repeated trace, timing and output matrix. Those generated
C hashes begin `15f51172cf2f` and `84e40684af8b` respectively.

Pass the executable, frozen entry, frozen stdlib and JSON output
to `measure.py` under `taskset -c 0-7`. A cut prefixed with `s`
uses a signature return, `r` uses a body return, and `p` splits
the child's inherited large page mappings.

- Use `--trace --cut s541417 --cut s217894 --cut s673585
  --cut 177 --cut 323611 --cut 229338` for the first cuts.
- Use `--trace --rounds 3 --cut 177 --cut p177 --cut 323611`
  for the repeated trace, and `--rounds 9 --cut 177 --cut p177`
  for plain timing.
- Use `--trace --rounds 3 --cut 299363 --target 244625` or
  `--target 286275` for the two nested timing series.

For a mutation capture, apply `capture.py` to the generated lane C
with [write-trace.py](../reverse-writes/write-trace.py) as the
recorder argument. Use the same frozen flags, set
`GOOSE_ENGINE_LANE=177:226773`, `GOOSE_ENGINE_LANE_TRACE=1`,
`GOOSE_ENGINE_LANE_CAPTURE` to a scratch output prefix and
`GOOSE_ENGINE_LANE_CAPTURE_BODY` to one of the selected functions.
For the direct captures use `299363:244625` or `299363:286275`.
Feed the two archived row files, the C and the existing
[write-metrics.py](../reverse-writes/write-metrics.py) reader into
`footprints.py` by passing their common prefix.
