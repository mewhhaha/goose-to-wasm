# Preserve large pages during the Blot2 worker launch

A guarded launch image keeps 94 MiB of the coordinator's node array
on large pages through `prepare`, up from 24 MiB with the inherited-page
launch. Splitting the image copy into 2 MiB jobs reduces median copy
time from 9.19 ms to 3.80 ms. The two workers still install
`initOpen` and `prepare` and match checked IR, Wasm64, and four
warnings at 1, 4, and 8 jobs. The plain cold comparison still favors
ordinary checking at the paired median.
[Output proof](sharded-proof.json.gz) · [Timings](summary.json)

## Build a launch plan for the new second worker

The previous guarded plan was recorded for `complete`. Using it
unchanged with `prepare` rejects a worker. Recording the two actual
workers and coordinator writes at cut 9854 gives the union of launch
pages needed by `initOpen` and `prepare`. The inventory run
installs both checkpoints and matches the Wasm and warning digests.
Its overall runner result is false because access instrumentation omits
the normal packing markers.
[Old-plan rejection](mirror-old.log.gz) · [Access inventory](access.log.gz)

The whole generated plan fails staging and falls back to inherited
pages. The plan limited to the node, type and symbol arrays stages
8,209 pages and preserves 94 MiB of large pages in the node array.
The selected five-table plan also protects effect-list heads and
nonnegative expression facts. It copies 9,987 pages and retains
26 MiB of large pages in effect-list heads. They retain 8 MiB with
the inherited-page launch. Adding the return-root and
specialization-row heads in the same plan also fails staging.
[Generated inventory](plan.json) · [Three-table proof](mirror-proof.json.gz) ·
[Five-table plan](durable-effects.txt) · [Wider probe](smoke-durable-heads.log.gz)

The five-table plan's copy originally assigned each contiguous mapping
to one participant. The largest mapping contains most of the copied
node pages. The new path keeps the same mappings and partitions their
copy work into 55 disjoint jobs. It retains the serial copy for one
job and the existing per-mapping copy when the child populates its own
mappings. Including the guard setup, median launch-plan preparation
falls from 11.28 ms to 5.39 ms.
[Copy implementation](shard-copy.c) · [Copy comparison](sharded-phases.log.gz)

## Compare cold compilations

All arms in each series use the same Clang 23.1.5 `-O2` executable
and frozen Blot2 inputs. The host is a Ryzen 7 7800X3D, pinned to
CPUs 0–7. The workload is an uncached direct Wasm64 `-O0 --jobs 8`
compile. The timed arms rotate each round and check the output and
warnings. Each worker arm also checks both installation events.

| Nine phase runs | Paired cold change vs ordinary | Paired pure checking change | Paired lifetime change | Cold wins |
| --- | ---: | ---: | ---: | ---: |
| Inherited pages | +63.8 ms | +28.5 ms | +21.6 ms | 0/9 |
| Five-table image, per-mapping copy | +62.7 ms | +28.6 ms | +8.1 ms | 0/9 |
| Five-table image, sharded copy | +38.2 ms | +24.5 ms | +11.0 ms | 2/9 |

The sharded arm is 45.5 ms faster than the inherited-page installer
at the paired median in this series. The 95% resampling interval for
that comparison is −66.6 to −10.3 ms. Against the per-mapping copy,
the paired cold change is −29.8 ms with an interval of −47.1 to
+28.7 ms. The isolated copy and launch-plan times give the direct
measurement of the change in preparation cost.
[Phase runs](sharded-phases.json.gz) · [Separate three-table series](mirror-phases.json.gz)

In 16 plain pairs, the sharded installer is **23.1 ms slower** than
ordinary checking at the paired median and wins six pairs. The
95% interval runs from −27.5 to +65.1 ms. The ordinary and worker
medians are 1,626.5 and 1,667.5 ms. The comparison leaves a repeatable
cold speedup unproven.
[Plain runs](sharded-plain.json.gz)

## Verify the join and locate the remaining cost

The sharded audit uses the mirror's page-flag validator, which rereads
skipped pages, and compares the second join after actually installing
the first worker. Nodes, symbols, specialization order and all root,
effect and return-root lists agree with ordered checking. Of the 37
tables in the separate state comparison, 34 match byte for byte.
Two index extents with empty tails and one scratch flow tag differ.
[Ordered audit](sharded-audit.log.gz) · [Dependency comparison](sharded-dependencies.json.gz)

In the profiled series, the second packet is ready 24.5 ms before
demand and the sharded join takes 17.8 ms. The reference checks
`prepare` in 24.2 ms at the median in those runs. The coordinator's
prefix before demanding `prepare` is where most of the pure-checking
regression now appears. It takes 121.8 ms in the sharded worker arm
and 94.4 ms with ordinary checking. Prefix kernel time rises from
3.1 ms to 29.3 ms, and minor faults from 1,684 to 10,271.

The incremental follow-up is to split those prefix faults by launch,
first installation, and intervening ordered work. That identifies
which remaining shared scratch mappings are worth excluding from the
forks. Closing the measured kernel-time gap would recover up to about
26 ms in this series, before paying for any extra staging. Varying
the copy job size has only the remaining 3.8 ms of copy time to save.
[Coordinator prefix follow-up](../prepare-prefix-cost/README.md)

The larger change is to schedule resumable body slices against
immutable inputs and keep their mutable allocations private, so they
can share the coordinator's address space without inheriting writable
arenas via fork. The root-version proof records the ordered state these
slices need. This path also needs a body-level publication interface
and a measured scheduler before it can establish a cold gain.

## Reproduce

Start with the frozen inputs, verified-root C and install runner from
the [body-root version experiment](../body-root-versions/README.md#reproduce).
The input C SHA-256 is
`4fa7e29d915e6ed6ab6c7ef5f9a55b2e417ede300ed99d9d4bba112215b678fb`.
Keep the existing `prepare` options and use the same check wrapper.

- For the inventory use `--only install --worker-access
  --write-inventory` before selecting a launch plan. Run
  [the dual-snapshot plan generator](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/dual-snapshot/plan.py)
  on the access log and verified-root C with `--dirty-minimum 512`.
  Run `filter-plan.py INPUT OUTPUT 4 5 10 37 55` for the
  published plan. Select only 4, 5 and 10 for the three-table series.
- For the sharded compiler apply `shard-copy.py` and rebuild with
  `-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
  Apply `launch-run.py` and `shard-run.py` to successive runners.
- For the proof set `--dual-hybrid-plan durable-effects.txt
  --mirror-guards --mirror-pages --shard-mirror-copy --rounds 0`.
  Use those layout options with the ordered audit from the
  previous experiment and add `--validate-mirror-pages`.
- For the phase comparison select the same plan and use
  `--compare-durable --compare-mirror-copy --rounds 9 --no-proof
  --phase-stats --data-pages --serial-spans` in place of the proof's
  last four options. Omit `--compare-mirror-copy` and choose the
  three-table plan when using the earlier compiler.
- For the plain comparison use the proof's layout options with
  `--rounds 16 --no-proof`. Run `summarize.py RUNS OUTPUT
  mirror-phases sharded-phases sharded-plain` on the results.
