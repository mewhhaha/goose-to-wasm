# Start the completing worker before parsing

The completing process starts before compiler initialization and builds
its own frontend state from the same frozen inputs. The coordinator
keeps its own checker arrays. The two processes share only the result
packet, allocation trace, append storage, and a small record of the
launch boundary. At the same ordered call, both record table lengths,
row widths, live prefixes, allocation cursors, and function identity.
The coordinator rejects a mismatched shape before installing the packet.
The worker checks the same three prerequisites and publishes `complete`.
The coordinator checks `initOpen` in order and adopts the same 1,313 body
entries as in the [forked version](../README.md).

A separate mapping probe preserves **92 MiB** of node huge pages at the
join with neither writable-page preparation nor `MADV_COLLAPSE`. The
coordinator reaches demand in 81.6 ms and takes 16.8 ms to install the
result. The worker's ownership packet is ready 12.5 ms before demand.
The installed Wasm64 and ordered warnings match. A separate audit
compares all 37 durable tables and all 173,153 ordered root lists by
content. [Mapping trace](early-install.log.gz) ·
[Ordered-state audit](early-audit-second.log.gz).

## Separate the fork cost from the repeated parse

The private worker reduces pure checking in all 15 pairs of the
three-arm comparison and in 14 of 15 pairs of the repeat. Its
concurrent frontend adds **16.3 ms** to the coordinator's parse
at the paired median in both series. The cold gain does not
replicate across these two series with unrestricted scheduling.

| Series and variant | Ordinary median cold wall | Variant median cold wall | Paired parse | Paired pure checking | Paired cold change | Cold wins |
|---|---:|---:|---:|---:|---:|---:|
| Three arms, forked with page repair | 1,585.9 ms | 1,611.2 ms | +1.4 ms | +9.3 ms | +35.9 ms | 2/15 |
| Three arms, private frontend | 1,585.9 ms | 1,569.5 ms | +16.3 ms | −11.8 ms | −3.1 ms | 9/15 |
| Two arms, private frontend | 1,532.6 ms | 1,534.0 ms | +16.3 ms | −13.0 ms | +1.5 ms | 7/15 |

All 60 rows from the three-arm series pass, including the full
ordered-state comparison and the matching IR, Wasm, and warnings
at one, four, and eight jobs. The repeat verifies the emitted Wasm
and warnings in every pair. [Three-arm results](early-paired.json.gz) ·
[Independent repeat](early-repeat.json.gz).

## Limit the private worker's scheduling pressure

The worker can cap its own native pool and lower its process priority
on Linux. The coordinator uses the requested eight jobs throughout.
All four schedules pass a separate full state audit. In a six-round
sweep on eight physical cores, a four-thread cap has the lowest
wall median relative to ordinary. Parse plus pure checking remains
within 0.2 ms of ordinary in the two best phase comparisons. This
run is useful for selecting schedules. Lifetime timing variation
contributes most of the apparent cold gains in the sweep.

| Worker pool and nice increment | Paired parse | Paired pure checking | Paired parse plus pure checking | Paired cold change |
|---|---:|---:|---:|---:|
| Default | +15.5 ms | −10.9 ms | +6.2 ms | −14.9 ms |
| 2, 0 | +7.3 ms | −4.4 ms | +3.4 ms | −23.7 ms |
| 4, 0 | +16.5 ms | −14.0 ms | −0.2 ms | −24.7 ms |
| 8, 4 | +21.4 ms | −14.8 ms | +3.1 ms | −17.3 ms |
| 4, 4 | +14.8 ms | −16.3 ms | −0.1 ms | −13.2 ms |

The combined phase column takes the median of each round's summed
parse and pure checking times. It differs from adding the medians of
the two columns. [Scheduling sweep](early-schedule-sweep.json.gz) ·
[Four-thread audit](early-schedule-4-0.log.gz).

A separate 15-round comparison gives all arms access to the
host's 16 logical CPUs. With a four-thread worker cap, parse adds
8.2 ms and pure checking saves 8.6 ms at their paired medians.
The paired median for both phases together is **5.6 ms slower**.
The cold wall median is 10.1 ms faster in this series, with eight
wins and seven losses. The unrestricted worker is 10.4 ms slower
cold. All 60 state and output rows pass. Changing affinity does
not establish a repeatable overall gain.
[Whole-host comparison](early-full-host.json.gz).

## Reproduce

Generate the [asynchronous restoration source](../README.md#reproduce)
and apply [early-worker.py](early-worker.py). Build with Clang 23.1.5
using the existing `-O2` flags. Apply [early-run.py](early-run.py) to
the generated coordinator comparison runner and use its usual five
positional arguments. Pin CPUs 0–7. Both experiments use the same
binary, frozen Blot2 and standard library, direct `-O0` Wasm64, eight
jobs and an empty compiler cache. Cold means no compiler cache and
leaves normal filesystem caching enabled. The process ends after
emitting Wasm.

Use these common options.

```sh
--rounds 15 --freeze --ordered-prelude 362578,1021135,1020802 \
  --root-audit --split-apply --launch 9721
```

Compare the private frontend with both the forked and ordinary compiler
using `--async-collapse --prefault-plan prefault-smallpages.txt
--compare-private-frontend`. The forked arm uses the writable-page plan
and asynchronous mapping repair. The private frontend needs neither.
For the two-arm repeat against ordinary, use `--private-frontend
--no-proof`. Add `--data-pages` only in separate mapping probes.

For scheduling experiments apply [early-schedule.py](early-schedule.py)
after `early-worker.py`, and [early-schedule-run.py](early-schedule-run.py)
after `early-run.py`. Use `--private-frontend` to set the default private
arm. Each `--schedule JOBS:NICE` adds a candidate with that cap and
priority increment. Use `--only-schedule JOBS:NICE` instead to select
that schedule for the default candidate. The initial sweep uses
`--rounds 6 --no-proof` and schedules `2:0`, `4:0`, `8:4`, and `4:4`.
The whole-host comparison uses CPUs 0–15 and `--schedule 4:0`
with the usual 15 rounds and checks enabled.
