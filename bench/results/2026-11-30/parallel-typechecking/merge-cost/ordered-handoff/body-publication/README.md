# Reduce the work in both Blot2 handoffs

The [two-checkpoint experiment](../dual-snapshot/README.md) replaces the
ordered `initOpen` and `complete` checks with independent worker results.
This follow-up measures which rows the workers need to send and how
long their packets take to encode. It uses the same frozen Blot2 tree
and stdlib, Clang 23 `-O2`, direct Wasm64 at `-O0 --jobs 8`, CPUs
0–7, and no compiler cache.

## Keep the existing specialization owners

The explicit handoff profile at call 9854 spends a median 7.8 ms in
the first specialization index and 0.4 ms in the second. The first
hash grows even though the existing declaration-to-specialization
links are valid. Enabling the existing
[owner-prefix path](../../README.md#find-the-cost-of-the-first-join)
keeps those links and rebuilds the hash separately.

In five matched rounds, the first index goes from 9.0 to 0.4 ms
and the first join from 25.8 to 17.6 ms. The second join increases
from 16.0 to 24.8 ms. The coordinator gets to the second demand
sooner and has to wait for its packet. The prefix change saves
5.2 ms of pure checking at the paired median against ordinary
worker publication. It remains 14.3 ms slower in pure checking
than serial checking in this series. Both joins and the 1/4/8-job
checked IR, Wasm and diagnostics agree.
[Profile](profile-9854.log.gz) · [Earlier launch](profile-548343.log.gz) ·
[Prefix comparison](spec-prefix-profile.json.gz).

## Omit four derived indexes

The coordinator already reconstructs the name table, linked symbol
scope and hash arrays, and the specialization-owner list from
authoritative rows. The worker keeps its own usable indexes during
checking. The packet omits those four arrays and the worker leaves
them out of first-write tracking.

| Packet at call 9854 | Before | After | Saved preimages before | Saved preimages after |
|---|---:|---:|---:|---:|
| `initOpen` | 7,625,144 B | 7,543,760 B | 4,921 pages | 4,525 pages |
| `complete` | 9,248,822 B | 9,162,370 B | 5,073 pages | 4,771 pages |

Both joins pass the durable table audit. All 37 rows in this series
match expected checked IR, Wasm and diagnostics, including one,
four and eight jobs. These runs overlap a separate local workload
and see a median CPU pressure rate of 85%. They establish the changed
packet contents and correctness.
[Packet results](derived-profile.json.gz) · [Packet trace](derived-profile.log.gz).

## Encode the node table in a different thread

The coordinator reads each durable table through its packet offsets.
The node encoder gets one half of the existing sparse address range.
The other encoder gets the other half. They have separate cursors
and counters. The worker joins the node encoder before sending the
packet, so a coordinator can only see a complete result. Each
worker still checks the same function group, and the coordinator
still applies the packet in canonical order.

The launch at 9854 passes all 76 table comparisons with the split
encoder. The earlier exact launch at 548343 also passes with the
guarded hybrid image for the five frequently written tables.
[9854 audit](pack-audit-9854.log.gz) · [548343 audit](pack-audit-548343.log.gz).

In nine rotating rounds at 9854, the split encoder cuts the first
packet's encode time from 9.5 to 7.4 ms and the second from 10.2 to
7.2 ms. Both paths send the same bytes and all 43 rows pass. The
split reduces pure checking relative to the single encoder and
still takes 7.1 ms longer than the ordinary checker at the paired
median. CPU pressure is about 8%. The cold bootstrap interval
against the ordinary checker spans −110.8 to +167.3 ms.
[Comparison](pack-paired-9854.json.gz) · [Packet trace](pack-paired-9854.log.gz).

## Combine the changes on the plain CLI path

The combined mode preserves the specialization-owner prefix, omits
the four derived arrays, encodes the node table separately, and
shares a guarded launch image for the frequently written tables.
Two 24-pair series compare the same executable with ordinary
checking. They omit the phase statistics output from both arms.

| Launch | Ordinary cold median | Combined cold median | Paired cold change | 95% bootstrap interval | Cold wins |
|---|---:|---:|---:|---:|---:|
| 548343 | 1,584.9 ms | 1,597.4 ms | +14.7 ms | +8.1 to +24.6 ms | 5/24 |
| 9854 | 1,667.1 ms | 1,674.8 ms | +17.2 ms | −8.8 to +34.7 ms | 9/24 |

Both packets install in all timed pairs and produce the expected Wasm
and diagnostics. The 9854 series passes all 56 rows. At 548343, two
processes interleave the fragments of their ancestor trace in one
untimed output check. The four compiler warnings and Wasm still match.
The stray trace fragment changes the harness's diagnostic hash.
`ancestor-log.py` emits each ancestor line in a single pipe write.
With that change the earlier launch passes all eight proof rows
again. The final executable also matches the previous compiler on
all 10,061 ordinary-path output and diagnostic comparisons.
A separate missing-page test rejects the combined worker path and
produces the ordinary Wasm and diagnostics.
[Earlier run](combined-548343.json.gz) ·
[Earlier raw output](combined-548343.log.gz) ·
[Later run](combined-9854.json.gz) ·
[Corrected proof](atomic-proof-548343.json.gz) ·
[Ordinary-path equivalence](equivalence-summary.json) ·
[Fallback proof](pack-reject-9854.log.gz).

## Can the second worker reuse completed callees?

Separate traces match stable function and token IDs across the
coordinator, the adopted `initOpen` body, and the second worker.
At both launches, 50 second-worker intervals have a completed
producer. Selecting disjoint intervals estimates at most 2.0 ms
at 548343 and 2.3 ms at 9854, before validating and transferring
any summary. Those intervals cover 71 body entries. Allowing the
consumer to wait for a producer adds no candidate in these samples.
These are timing bounds for stable declarations in two instrumented
runs. They leave out new specializations and require a semantic
handoff before any of the time can be recovered.
[548343 intervals](ready-intervals-548343.json) ·
[9854 intervals](ready-intervals-9854.json).

Reusing those ready callees would be a bounded extension to the root
exchange. The measured opportunity is smaller than the 15–17 ms
paired cold gap. A larger experiment should assign body-local
writable storage from the start and publish complete specialization
and effect summaries at ordered call boundaries. That requires
changes to checker storage and dependency handling. It would let one
worker start the next group without rebuilding or reconciling whole
tables. The [`build` probe](../build-group/README.md) measures about
22 ms of ordered checking in the next group. That is available
work to test against the current gap, with publication costs still
to measure.

## Reproduce

Generate the final C and runner from the
[two-checkpoint experiment](../dual-snapshot/README.md#reproduce).
Apply `derived.py` and `pack-split.py` to the C. The final compiler
also applies `ancestor-log.py` and `body-profile.py`. The timing series
used C through `pack-split.py`, and the packet-size series used C
through `derived.py`. Rebuild with the same Clang command.
Apply `plain-run.py` from the
[first-write experiment](../worker-snapshot/README.md#reproduce),
then `derived-run.py` and `pack-split-run.py` to the runner.
Use the inherited five positional paths and common flags. Add
`--spec-prefix --body-publication --pack-split` to enable the
combined path. Use `--compare-body-publication` or
`--compare-pack-split` in place of its corresponding opt-in
to compare that change against the same executable.

Regenerate the earlier guarded plan with `python3 ../dual-snapshot/plan.py
access-548343.log.gz SOURCE PLAN_DIR --dirty-minimum 512`. The
[training trace](access-548343.log.gz) uses ordinary fork mappings
under `thp-exec off`, the 548343 launch, and
`--spec-prefix --worker-access --write-inventory --only install`.
Use `--launch 548343 --dual-hybrid-plan PLAN_DIR/hybrid.txt` to
run that window variant. Use the same training options at 9854
with its [access trace](access-9854.log.gz). The combined comparisons
use `--rounds 24 --plain-output`.

Use the final compiler with `--rounds 0 --plain-output` to rerun
the proof matrix. For the callee timing, use `--only install
--profile-checks` and run `python3 ready.py TRACE REPORT`.
