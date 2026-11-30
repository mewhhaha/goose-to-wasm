# Prepare the parallel checker handoff

The completing worker still replaces 1,313 ordered body checks on
frozen Blot2. These experiments test how much of the remaining cold
cost comes from reading its result and copying the coordinator's pages.
All timed arms use direct Wasm64 at `-O0 --jobs 8`, CPUs 0–7, the same
Clang 23.1.5 `-O2` executable within each series, and no compiler cache.
Each series has its own ordinary control.

## Prepare packet reads while the coordinator checks

A background helper polls the worker's existing packet pipe. Once the
worker signals readiness, the helper prepares readable pages for the
used packet and its shared append ranges. The coordinator still reads
and verifies the ready marker and performs the ordered merge. It adopts
the helper's completed append mapping at demand. The worker's process
could still be finishing its ownership tape when the helper starts.

The helper prepared 2,246 packet pages and 3,877 append pages in the
state-audit smoke run. Median preparation is **0.99 ms** in the timed
series, with a **2 µs** thread join. The median ordered join is **15.9 ms**
with preparation and **16.3 ms** without it. Coordinator join faults stay
near 2,200 in both cases. Preparing the source pages removes little of
the coordinator's overall reconciliation and placement cost.

| Variant | Median cold wall | Paired cold change | Paired pure checking change |
|---|---:|---:|---:|
| Ordinary | 1,846.7 ms | — | — |
| Private frontend, four worker parse threads | 1,902.9 ms | +35.2 ms | −6.7 ms |
| Same worker, background packet preparation | 1,880.7 ms | +41.7 ms | +1.1 ms |

Relative to the unprepared private frontend, the preparation arm's paired
pure checking change is +0.4 ms and its cold wall change is +18.0 ms.
All 51 rows pass, including the 37-table audit and exact Wasm, checked
IR, and diagnostics at one, four, and eight jobs.
[Matched comparison](prepare-paired.json.gz) · [Audit trace](prepare-smoke.log.gz).

## Separate the hot mappings first

The [parallel copy](../worker-pages/README.md) already builds a private
worker copy of each hot table shard in about 5 ms, while the coordinator
starts checking. In the mapping probe this leaves 62 MiB of node huge
pages after installation. Two alternatives change the ordering.

- The coordinator waits for the worker's replacement mappings before
  it resumes checking. The median wait in the timed series is 5.2 ms.
- The coordinator makes the same copies before forking. `MADV_DONTFORK`
  keeps the original ranges out of the child. The worker moves each
  copy to its original virtual address. The coordinator retains the
  original mappings and drops its reference to the copies. Each compiler
  continues with the same region addresses and table contents.
  [Linux madvise documentation](https://man7.org/linux/man-pages/man2/madvise.2.html) ·
  [Linux mremap documentation](https://man7.org/linux/man-pages/man2/mremap.2.html).

Both modes retain **90 MiB** of node huge pages in the mapping probes.
The ordinary compiler retains 92 MiB. The mapping changes preserve the
37 audited tables and all 173,153 ordered root lists by content.
[Wait trace](copy-order-install.log.gz) ·
[Separate mapping trace](isolated-copy-install.log.gz).

| Variant | Coordinator prefix minor faults | Median join | Paired cold change | Paired pure checking change |
|---|---:|---:|---:|---:|
| Worker copies while coordinator checks | 11,175 | 14.9 ms | +2.1 ms | +10.3 ms |
| Coordinator waits for worker copies | 9,556 | 14.9 ms | −4.1 ms | +6.1 ms |
| Private copies before fork | 9,532 | 14.7 ms | +36.1 ms | +4.8 ms |

Ten rotating rounds compare each variant with ordinary. All 62 rows
pass. The wait variant wins five cold pairs. The private-copy variant
wins four. Keeping huge pages leaves a smaller pure-checking regression,
and the cold times still vary across rounds.
[Four-arm results](isolate-paired.json.gz).

## Isolate the next four frequently written tables

The wider copy includes the effect-list, nonnegative, root-node,
and body-token tables. These were the four largest write cohorts
outside the original hot arrays. The additional active table prefixes
cover 42.4 MiB. The node huge-page footprint stays at 90 MiB in the
separate mapping probe.

| Variant | Median cold wall | Prefix minor faults | Prefix system time | Paired cold change | Paired pure checking change |
|---|---:|---:|---:|---:|---:|
| Ordinary | 1,621.2 ms | — | — | — | — |
| Copy three hot tables before fork | 1,671.9 ms | 9,533 | 19.4 ms | −10.0 ms | +8.5 ms |
| Copy seven hot tables before fork | 1,646.0 ms | 6,969 | 16.7 ms | −21.7 ms | +5.7 ms |

The wider preparation takes **8.4 ms** versus 4.8 ms for three tables and
leaves an **11.2 ms** packet lead. Both variants win seven of twelve cold
pairs. Lifetime variation accounts for most of the paired cold difference.
All 51 rows pass, including the wider mode's state audit and the output
matrix. [Matched comparison](wide-paired.json.gz) ·
[Wider mapping probe](wide-install.log.gz).

The [sparse replica experiment](sparse-replica/README.md) records 763
pages of overlap between 9,790 coordinator writes and 10,913 worker
accesses in the one-page diagnostic. Guarded sparse replicas cut the
copy volume and continue to match the ordered output. Two independent
cold repeats leave the speedup open. A [probe of `build`](build-group/README.md)
follows the same handoff to the next ordered group and isolates its
recursion and binding dependencies.

The [earlier launch and mapping experiments](earlier-launch-and-pages/README.md)
account for overlapping expansion work, then replace only the
worker mappings that intersect the coordinator's writes.

The [worker snapshot experiment](worker-snapshot/README.md) moves
copying off the coordinator and waits only at writes to windows
the worker still holds. It preserves the exact handoff and measures
the remaining cold variation without phase statistics.

The [two-worker launch image](dual-snapshot/README.md) shares the
input page copy across both checkpoints and verifies the expansion
budget and checker tables at each join.

The [packet work experiment](body-publication/README.md) removes
four coordinator-rebuilt indexes from the worker packets and
tests encoding the main node table in parallel.

## Reproduce

Start with the [parallel worker-copy compiler and runner](../worker-pages/README.md#reproduce).
Apply `prepare.py`, `copy-order.py`, `isolated-copy.py`, and `wide-isolation.py`
in order, with fresh paths for each output. Apply `run.py`, `order-run.py`,
`isolate-run.py`, and `wide-run.py` to the corresponding runner. Build with
`clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

Use the previous runner's five positional paths and the common options.

```sh
--freeze --ordered-prelude 362578,1021135,1020802 \
  --root-audit --split-apply --launch 9721
```

- Packet preparation uses `--only-schedule 4:0 --rounds 12 --compare-packet-prepare`.
- The mapping order comparison uses `--worker-copy --rounds 10 --compare-copy-order --compare-isolated-copy`.
- The wider comparison uses `--worker-copy --isolated-copy --rounds 12 --compare-wide-isolation`.
- For a separate mapping probe add `--data-pages` and `--only install` or `--only audit-second`.
