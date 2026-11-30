# Give the worker sparse private checker tables

The worker and coordinator share the parse and its ordinary preparation.
Before forking, the coordinator copies only the pages that the worker
needs in selected tables. It retains its original mappings. The worker
moves the sparse copies into the inherited virtual addresses and guards
the omitted pages. A guard hit rejects the worker before any of its
result is accepted. The coordinator then checks the call in the usual
order. The state still requires the same ordered merge.

This prototype uses an access plan from a separate run of the frozen
Blot2 workload. The plan describes pages and table lengths. Each worker
checks the real bodies and generates the result for that compile.

## Measure the intersection between the two checkers

The diagnostic protects inherited pages and records first worker
reads, writes, and copies performed by write tracking. The coordinator
records its dirty pages over the same launch-to-demand interval. The
probe disables transparent huge pages within this process tree to
collect a 4 KiB page inventory. Dedicated diagnostic runs are outside
the timing series. Both traces verify the 37 durable tables and 173,153
ordered root lists by content.

| Diagnostic write granule | Coordinator dirty pages | Worker accessed pages | Both | Coordinator-only writes |
|---|---:|---:|---:|---:|
| One page | 9,790 | 10,913 | 763 | 9,027 |
| Four pages | 9,790 | 12,127 | 824 | 8,966 |

Only 333 of the 6,346 dirty node pages overlap in the one-page trace.
The replica plan selects the primary node, type and symbol arrays and
other tables with at least 64 coordinator-dirtied pages. There are 11
selected tables with 46,906 mapped pages. It copies 6,866 pages with the
one-page plan and 10,442 with the four-page plan, about 27 and 41 MiB.
[One-page inventory](access-footprint.json) ·
[Four-page inventory](access-granules-footprint.json).

The initial attempt used the one-page trace with four-page tracking.
The worker touched an omitted page and rejected the packet. The configured write granule changes the reads performed by the
tracker. Capturing those reads in the four-page diagnostic gives a
separate exact plan. A test deliberately omits a needed group. The
worker rejects with exit 96 and the ordinary path emits the expected
Wasm64 and warnings. [Initial rejection](sparse-audit-second.log.gz) ·
[Deliberate page omission](one-sparse-reject.json.gz).

## Compare cold builds

The timed jobs use direct Wasm64 at `-O0 --jobs 8` and no compiler cache.
Each series has its own ordinary control and uses one Clang 23.1.5
`-O2` executable pinned to CPUs 0–7. The bounds on each timing are
per round and include the whole compile through Wasm emission.

| Write granule and mode | Preparation | Prefix system time | Packet relative to demand | Paired pure checking change | Paired cold change |
|---|---:|---:|---:|---:|---:|
| One page, dense seven-table copy | 7.9 ms | 17.6 ms | 5.0 ms early | +3.8 ms | +12.8 ms |
| One page, sparse replica | 6.3 ms | 13.2 ms | 5.0 ms late | +4.7 ms | +21.9 ms |
| Four pages, dense seven-table copy | 8.4 ms | 15.8 ms | 10.4 ms early | −4.7 ms | −5.6 ms |
| Four pages, sparse replica | 7.3 ms | 13.7 ms | 4.4 ms early | +1.4 ms | +5.2 ms |

The physical-copy saving helps coordinator system time. The sparse
worker pays for guarding the absent ranges and reaches the join later.
All 51 one-page rows and 60 four-page rows pass, including the 37-table
ordered audit, all checked nodes, and exact IR, Wasm, and diagnostics
at one, four, and eight jobs.
[One-page comparison](one-sparse-paired.json.gz) ·
[Four-page comparison](granules-sparse-paired.json.gz).

## Guard the omitted pages without splitting mappings

The worker can install lightweight Linux guard pages, or inherit them
from the coordinator's temporary replica. Inherited guards move with
the mappings and survive the existing `mprotect` calls. On a kernel
that rejects the advice, the experiment keeps `PROT_NONE` for the
omitted ranges. Both methods pass the exact state audit and the test
that exercises a missing page. [Linux madvise documentation](https://man7.org/linux/man-pages/man2/madvise.2.html) ·
[Inherited guard fallback](guard-early-reject.log.gz) ·
[Worker guard fallback](guard-late-reject.log.gz).

| Guard mode | Worker guard installation | Total replica preparation | Paired pure checking change | Paired cold change | Cold wins |
|---|---:|---:|---:|---:|---:|
| Worker `mprotect` | 2.9 ms | 7.3 ms | +0.2 ms | +23.4 ms | 3/10 |
| Worker lightweight guard | 1.5 ms | 7.0 ms | −1.7 ms | +16.6 ms | 4/10 |
| Inherit lightweight guards | 0 ms | 5.4 ms | −3.7 ms | −11.4 ms | 5/10 |

All 62 comparisons and checks pass. The small cold difference in the
inherited mode comes with five cold wins and five losses in this
series. [Guard comparison](guards-paired.json.gz).

## Transfer the sparse buffers and retire the result

A replica can use shared backing for its temporary sparse buffer.
The coordinator drops that mapping after the fork. The worker then
uses the same bytes at its own checker addresses. Separately, a helper
can unmap the consumed result and its append view after all row writers
have joined. In the merge probe, the foreground cleanup drops from
2.06 ms to 0.02 ms. The background work still takes about 2 ms.
[Foreground cleanup probe](result-close.log.gz) ·
[Asynchronous cleanup probe](result-dispose.log.gz).

| Sparse backing and cleanup | Preparation | Ordered join | Paired pure checking change | Paired cold change | Cold wins |
|---|---:|---:|---:|---:|---:|
| Private backing, foreground cleanup | 7.3 ms | 15.1 ms | +1.7 ms | +21.2 ms | 3/10 |
| Shared backing, foreground cleanup | 5.2 ms | 15.1 ms | +3.7 ms | +5.9 ms | 5/10 |
| Private backing, background cleanup | 7.1 ms | 13.5 ms | +10.2 ms | +36.8 ms | 4/10 |
| Shared backing, background cleanup | 5.1 ms | 13.2 ms | −4.3 ms | −19.5 ms | 6/10 |

All 77 rows pass with the same-binary ordinary control, including
an ordered audit for shared backing and the output matrix. The
shared-backing worker also rejects an intentionally missing page and
reproduces the ordinary output after fallback.
[Transfer comparison](release-paired.json.gz) ·
[Shared-backing fallback](shared-replica-reject.log.gz).

## Repeat the cold comparisons

The inherited guard and combined transfer variants each had a separate
24-round two-arm repeat against ordinary. Every timing emits the expected
Wasm64 and warnings. Both showed a reduction in pure checking and
finished slower cold at the paired median in the repeat.

| Variant | First paired cold change | Repeat paired cold change | Repeat paired pure checking change | Repeat cold wins |
|---|---:|---:|---:|---:|
| Inherit lightweight guards | −11.4 ms | +18.0 ms | −12.2 ms | 10/24 |
| Shared backing and background cleanup | −19.5 ms | +12.7 ms | −0.5 ms | 10/24 |

The inherited variant's lifetime analysis adds 30.3 ms at the paired
median in its repeat. The combined variant's adds 10.3 ms. Narrowing
join work remains useful evidence. The two repeats leave the overall
speedup unverified. [Inherited guard repeat](guard-early-repeat.json.gz) ·
[Transfer repeat](release-repeat.json.gz).

The small opportunity left in this handoff is moving more ownership
matching ahead of demand. One detailed profile puts all ownership work
at 3.6 ms and the node-map phase at 3.1 ms, which bounds the gain from
those stages. The larger route is to share immutable syntax and
signatures directly and keep writes in worker-owned state, removing
whole-page copy and dictionary work. The access diagnostic shows that
at most 824 of the 9,790 coordinator-dirtied pages were read or copied
by the worker at four-page granularity in this run. A compiler-level
layout would use declaration and effect dependencies and ordered
publication, avoiding a pre-recorded page-access plan.
[Detailed merge profile](result-close.log.gz).

## Reproduce

Start with the compiler and runner from the
[ordered handoff experiment](../README.md#reproduce), including its
wider table copying support. Apply `access-probe.py` and
`access-run.py` to add the one-page diagnostic. Apply
`sparse-projection.py` and `sparse-run.py` for the one-page replica.
Use `access-granules.py` for the compiler that records all reads
at its requested write granule. Add `kernel-guards.py` and
`guard-run.py` for the lightweight guard comparisons. Add `release.py`
and `release-run.py` for the backing and cleanup comparisons. Build each
compiler with `clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

For each diagnostic, run the compiler through
[the transparent huge page wrapper](../../../live-node-installation/thp-exec.c)
with `off`. Supply `--worker-access --write-inventory --only audit-second`
and the appropriate `--granule` once the runner exposes it. Run
`analyze-access.py TRACE GENERATED_C FOOTPRINT` and then
`replica-plan.py TRACE FOOTPRINT PLAN`. The latter accepts
`--omit-touched-page` for the fallback witness. The timing runs use
the compiler directly so that ordinary huge-page behavior remains intact.

The timing compiler and runner use the same five arguments and common
options as the ordered handoff experiments. Pass `--worker-copy` and
select one of the following comparisons.

- One-page and four-page dense comparisons use `--wide-isolation
  --compare-sparse-plan PLAN --granule 1` or `--granule 4` and 12 or
  15 rounds respectively.
- Guard timing uses `--sparse-plan PLAN --granule 4
  --compare-replica-guards --rounds 10`.
- Backing and cleanup timing uses `--sparse-plan PLAN --granule 4
  --replica-guard late --compare-transfers --rounds 10`.
- Verify exact fallback with `--sparse-plan MISSING_PLAN
  --expect-sparse-reject --only install` and the matching granule.
- Inherited guard repeat uses `--sparse-plan PLAN --granule 4
  --replica-guard early --rounds 24 --no-proof`.
- Transfer repeat uses `--sparse-plan PLAN --granule 4
  --replica-guard late --shared-replica --dispose-packet --rounds 24 --no-proof`.
