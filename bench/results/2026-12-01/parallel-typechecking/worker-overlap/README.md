# Measure and reuse overlapping Blot2 checks

The two independent workers repeat 126 matched function bodies,
including 45 specializations allocated after launch. The second
worker has a completed producer for less than 1 ms of this work.
A prototype reuses one finished callee with exact outputs and
ordered state. The measured result does not justify enabling
sibling reuse in the timing configuration.

## Measure whole bodies and specialization keys

The profiler keeps each body's start and end times in the existing
ownership tape. It uses the installer's unique matches, including
structurally matched specialization keys. The profile only matches
function checks, which account for 126 of the 218 common ownership
events. The rest include other allocations and enclosing events.

The table reports five runs per launch, with frozen Blot2 and stdlib,
Clang 23.1.5 `-O2`, direct Wasm64 `-O0 --jobs 8`, CPUs 0–7 on a
Ryzen 7 7800X3D, and no compiler cache. Both worker results install
and emit the pinned Wasm and warnings in all ten runs.

| Launch | Any matched work | Producer finished by entry | Ready specializations created after launch |
|---|---:|---:|---:|
| 9854 | 2.52 ms | 0.82 ms | 0.17 ms |
| 548343 | 2.48 ms | 0.80 ms | 0.14 ms |

Each column selects disjoint consumer intervals so nested checks count
once. These are medians of upper bounds before validation and transfer
cost. Waiting for a producer did not improve the median bound. The
first trace version allowed two workers to interleave diagnostic lines.
The reported runs write each frame record in a single pipe write.
[Profiles](overlap-summary.json) · [9854 intervals](overlap-9854.json.gz) ·
[548343 intervals](overlap-548343.json.gz) · [Interleaved trace excerpt](trace-interleave.log)

## Reuse a completed check while the first worker continues

The first worker publishes an available callee's summary through the
previously implemented dependency channel. The second worker asks only
for a stable declaration available in the shared launch prefix. The
existing checker verifies the formal and result types, flags, and effect
roots. When the packet is missing or rejected, it checks the body in
the usual way. The coordinator independently installs the first worker's
typed rows at the original call boundary.

Both launches can reuse `canonical` from `reuse/project.goose:238`
(function 363536, token 630203). Its summary carries two effects. The
first worker publishes it 3–5 ms before the second worker requests it
in the checked runs. Both ordered joins reproduce their 39 and 37
audited tables, including specialization order and root bindings. A
separate audit installs the first packet and compares the second.
The full install checks exact IR, direct Wasm64 and four warnings at
1, 4 and 8 jobs. These installs use inherited pages with the ordinary
first-write tracker.
[Output proof](reuse-proof.json.gz) · [Trace](reuse-proof.log.gz) ·
[Earlier audit](reuse-full-548343-trial.log.gz)

The guarded sparse launch reached a missing page after applying
`canonical`. It rejected the second result and emitted the ordinary
output. A separate trial reused summaries for `valid` and `init` in
`reuse/revision_inputs.goose`. The summary for `init` carried three
effects. Its ordered root action was still missing, so the root audit
rejected the worker. Both failures retain exact Wasm and warnings
after fallback.
[Guarded rejection](reuse-9854-625797.log.gz) ·
[Root-action rejection](reuse-9854-628619.log.gz)

Nine rounds rotate ordinary checking, both workers using inherited
pages, and the same two-worker configuration reusing `canonical`.
Every reuse run applies the summary and installs both worker results.
Compared with both workers checking the callee, pure checking changes
by +1.97 ms and cold wall by −10.90 ms at the paired medians. The
cold resampling interval is −36.8 to +47.3 ms. Relative to the
ordinary checker, the reuse variant adds 32.39 ms cold at the paired
median and wins zero of nine pairs. The experimental modes disabled
match all 10,061 usual output equivalence cases.
[Matched timings](reuse-timings.json) · [Raw timings](reuse-phase.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Check a larger boundary inside the server build

The earlier [ready-body trace](../../../2026-11-30/parallel-typechecking/ready-groups/README.md)
includes work already displaced by the two current installs. Replaying
three archived representative traces with the current 10.18 and
20.34 ms join costs advances later demand. The worker readiness times
stay fixed. With a hypothetical 1 ms handoff, the median opportunity for
additional groups is 12.26 ms. At 5 ms per handoff it is 5.91 ms. This
models available overlap before semantic validation and changes in
worker contention.

The 10092 trace selects the server's `prepare` at a 5 ms handoff.
It is an 18.77 ms ordered body inside `build`, with 13.77 ms of
simulated savings. The enclosing `build` result arrives 21.27 ms
after the adjusted demand in the same trace. A smaller group can
therefore be ready while the enclosing result is still blocked.
[Replay](archive-replay.json) · [Replay source](next-group.py)

Directly targeting `prepare` (call 1035240, function 1028544)
as the second independent checkpoint at launch 9854 gets a worker
packet ready **23.0 ms before demand**. That probe installs
`initOpen` and runs `complete` in order. The availability result
includes the time spent checking `complete` in order and does not
measure a three-install pipeline. The first state projection stops
at a duplicate extra row for dependent closure 1491297. The two
extra rows differ in the capture node they reference. Enabling the
existing structural capture matcher and extra-row matcher pairs that
capture group and 22 extra rows.

The audit then reaches final node comparison. The projected state
still contains 269 extra nodes. The first allocation-order divergence
is 65 rows after the ordered prefix, at node 1548159. Enabling
structural specialization keys and the extra alias options together
does not change that divergence. The 548343 launch reports a recursive
declaration error in the isolated worker. The 10092 launch reaches a
root outside its inherited symbol prefix. The larger result stays in
audit mode.
[Initial projection](prepare-9854.log.gz) · [Capture projection](prepare-alias.log.gz) ·
[Structural keys](prepare-alias-keys.log.gz) · [Other cuts](prepare-548343.log.gz),
[10092](prepare-10092.log.gz)

The next implementation target is the first divergent allocation
group in `prepare`. Trace the specialization and capture origins on
both sides of that group, then keep the already ordered rows when the
closure identities and types agree. This needs a byte-exact full
projection before testing actual installation. The longer path is to
publish body-owned rows by specialization key as a worker completes
each dependency, preserving ordered canonical IDs. The replay shows
why publishing an inner group can have more leverage than waiting for
the enclosing `build` result. The savings remain modeled until the
additional group is installed and timed.

## Reproduce

Generate the [ownership-first compiler and runner](../early-ownership/README.md#reproduce).
The input C SHA-256 is
`4463d7746e1b8f74a832b770ae7f0ec67d9c167c7b08e181dced0c58653f9d44`.
Apply [profile.py](profile.py) to the C and [run.py](run.py) to the runner.
Compile with Clang 23.1.5 `-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the inherited [check script](../launch-mirror/check.sh) and the frozen input.

- For profiles use `--index-bounds --early-ownership --mirror-guards
  --mirror-pages --profile-overlap --only install --plain-output`,
  with each launch and its pinned `--dual-hybrid-plan`. Concatenate
  the resulting trace members for [analyze.py](analyze.py).
- For reuse apply [reuse.py](reuse.py) and [reuse-run.py](reuse-run.py)
  next. Use `--launch 9854 --index-bounds --early-ownership
  --sibling-peers 630203 --require-sibling-application` with
  `--rounds 0 --plain-output` for the matrix. Use
  `--compare-sibling-peers --rounds 9 --no-proof` for timings.
  The earlier audit uses `--launch 548343 --only trial --plain-output`.
- For `prepare` use the reuse-capable compiler without sibling
  exchange. Use `--launch 9854 --index-bounds --early-ownership
  --stream-call 1035240 --stream-callee 1028544 --only audit-second
  --plain-output`. Apply [prepare-alias.py](prepare-alias.py) and add
  `--extra-alias` for the capture projection. These diagnostic runs
  stop on a mismatch. Disable core dumps for their reproduction.
