# Start the completion worker earlier and preserve coordinator mappings

The earlier launch at node 9674 now installs the `complete` group
with identical Blot2 output. The coordinator skips 1,313 ordered body
entries. The branch also tests keeping unused pages out of the fork
without copying the worker's entire selected set of pages. Both
experiments use the frozen inputs from the
[direct Wasm64 experiment](../../../README.md#reproduction-and-correctness),
`-O0`, no compiler cache, and CPUs 0–7 of the Ryzen 7 7800X3D host.

## Charge each expansion once

The earlier [launch 9674 audit](audit-9674.log.gz) matches all
1,546,751 checked nodes, all 37 durable tables, and 173,153 ordered
root lists by content. One scalar differs. The worker's count of
nodes charged against the `const for` expansion limit includes
509 clones already counted by the coordinator. The other much
earlier launch points (9246, 9417, 9603, and 10092) deliver larger
packets after demand and fail their state audits.
[Format flags at 10092](audit-10092.log.gz) · [Variable conflict at 9603](audit-9603.log.gz).

The expansion ledger records each successfully charged clone by row
ID in each checker. The validated node relocation identifies charges
that refer to the same clone. At 9674, the worker and coordinator
record 2,400 and 10,079 new charges. Pairing 509 gives the same
12,618 total as the ordered result. At 9721 the ledgers contain
1,891 and 6,020 new charges with no duplicates, and the total is
again 12,618. [Earlier audit](ledger2-audit-9674.log.gz) ·
[Existing launch control](ledger2-audit-9721.log.gz).

The installation checks and actual output at one, four, and eight
jobs pass at both launches. The early timing series includes a
concurrent build on the host. It measures no verified cold gain and
is kept for its state and output checks. The non-congested first
five rounds show an ordinary prefix near 80 ms and an ordinary
call near 44 ms. The candidate prefix takes 102–110 ms and the
join takes about 15 ms. The packets are already available at demand.
[Launch comparison](launch-compare.json.gz) ·
[Per-phase traces](launch-compare.log.gz).

A guard checks the ledger against the scalar deltas and the ordered
expansion limit before applying any rows. At limit 12,617 the
worker succeeds on its own earlier state. The ordered result
would exceed the limit. The coordinator rejects the packet, resumes
ordinary checking, and emits the same diagnostic at the same
source location with the same exit status as the serial control.
The normal limit passes a separate state audit.
[Budget rejection](guard-budget.log.gz) · [Guarded state audit](guard-valid.log.gz).

## Omit untouched ranges during fork

The previous [sparse replica](../sparse-replica/README.md) copies
10,442 pages of the selected tables and leaves the original
coordinator mappings in place. The alternative starts from the same
independently recorded worker access plan and coordinator writes.
It uses `MADV_DONTFORK` for groups the worker never accesses and
the coordinator is expected to write. The worker reserves the holes
at their original addresses with access guards. Other pages use
the kernel's usual copy-on-write. The parent restores inheritance
after the fork.

| Mode | Setup | Coordinator prefix | Prefix system time | Join |
|---|---:|---:|---:|---:|
| Ordinary | | 80.6 ms | 3.9 ms | 42.0 ms |
| Shared sparse replica | 5.89 ms | 107.5 ms | 16.6 ms | 13.0 ms |
| Omit 512-page groups | 0.14 ms | 108.6 ms | 22.3 ms | 13.9 ms |
| Omit 128-page groups | 0.29 ms | 105.1 ms | 14.0 ms | 13.7 ms |

Setup, prefix and join are per-arm medians from nine rotating
rounds. The 512-page and 128-page modes leave 7,168 and 11,776
pages out of the fork. The prior independent inventory identifies
4,333 and 7,044 would-be coordinator writes in those ranges.
Every run produces identical Wasm and warnings. Ordered audits
and installations at all three job counts pass, for 58 checks
total. Deliberately omitting a read page rejects that worker
and reproduces the ordered result.
[Comparison](inherit-paired.json.gz) · [Guard rejection](inherit-reject.log.gz).

The 128-page mode reduced full pure checking by 18.1 ms at the
paired median in that series. The cold compile increased by
36.0 ms. The 512-page mode increased cold time by 17.5 ms.
The smaller 16-page plan also passes every output check and saves
4.8 ms of pure checking in a separate series with higher host
pressure. Cold wall increases by 47.3 ms in that series.
[Smaller ranges](inherit-finer.json.gz).

The mapping probes leave 42, 50 and 46 MiB of the node table in
huge pages after the 512-, 128- and 16-page installs. The shared
sparse replica retains 90 MiB. The no-copy approach trades less
setup work for more copy-on-write and a different memory layout
during lifetime analysis.
[Replica mapping](mapping-replica.log.gz) · [512-page mapping](mapping-512.log.gz) ·
[128-page mapping](mapping-128.log.gz) · [16-page mapping](mapping-16.log.gz).

## Split the mapping at the coordinator's write boundaries

A third version groups pages into 2 MiB windows aligned in virtual memory
and examines the earlier inventory of coordinator writes. The
worker inherits windows with no coordinator writes in that
inventory. For the other windows it receives replacement
mappings with only its needed pages populated. This keeps the
write-heavy ranges out of copy-on-write without copying all
of the worker's accessed pages.

The worker copies 8,680 pages at the timing median, down from
10,442 in the sparse replica. The mapping probe retains 90 MiB
of the node table in huge pages. The ordinary serial call takes
43.7 ms at the median. The new handoff takes 13.3 ms and its
prefix takes 101.2 ms against 84.0 ms ordinary. All 42 runs
pass, including state audits and IR, Wasm, and diagnostics with
one, four, and eight jobs.
[Mapping](hybrid-mapping.log.gz) · [Audit](hybrid-audit.log.gz) ·
[Comparison](hybrid-compare.json.gz).

| Mode | Worker setup | Paired pure checking change | Paired cold change | Cold wins |
|---|---:|---:|---:|---:|
| Shared sparse replica | 5.11 ms | −15.9 ms | −12.4 ms | 6/9 |
| Replace coordinator-written windows | 4.66 ms | −11.8 ms | −32.7 ms | 7/9 |

The exploratory cold difference includes a 21.6 ms paired
decrease in lifetime analysis for the replacement mode.
The 24-round repeat alternates ordinary and the replacement
mode with an uninstrumented ordinary arm. It gives **29.1 ms
slower cold** at the paired median, wins eight pairs, and reduces
pure checking by 1.2 ms. Lifetime analysis increases by 12.9 ms.
All 48 rows emit the expected Wasm and warnings. Host CPU pressure
at the median sample rises from 10.5% in the first series to 13.5%
in the repeat. The cold gain does not reproduce.
[Two-arm repeat](hybrid-repeat.json.gz) · [Raw repeat](hybrid-repeat.log.gz).

A smaller improvement could reduce the remaining 4.7–6.0 ms of
replacement preparation. The larger route is to share immutable
syntax and type information, with private worker writes and a
smaller ordered publication step. The first aligned-window series
still adds about 17 ms between launch and demand. Avoiding that
work could retain more of the checking saved at the join.

## Reproduce

Start with the compiler and runner from the
[previous merge investigation](../build-group/identity-and-reuse/README.md#reproduce).
Use the C through `capture-alias.py` and the runner through
`extra-run.py`. Apply these transformations to successive C
and runner paths.

| C transformation | Runner transformation |
|---|---|
| `expansion-ledger.py` | `ledger-run.py` |
| `ledger-fallback.py` | `budget-run.py` |
| `inherit-pages.py` | `inherit-run.py` and `pressure-run.py` |
| `hybrid-pages.py` | `hybrid-run.py` |

Compile with `clang-23 -D_GNU_SOURCE -std=gnu11 -O2 SOURCE
-o COMPILER -lm -ldl -pthread`. Pass the same five positional
paths as the earlier runner. Use these common arguments.

```sh
--launch 9721 --ordered-prelude 362578,1021135,1020802 \
  --root-audit --freeze --split-apply --worker-copy --packet-prepare \
  --expansion-ledger --granule 4
```

- Compare launch 9674 with `--compare-launch 9674 --wide-isolation
  --serial-spans --rounds 8`.
- Check rejected budget adoption with `--launch 9674 --wide-isolation
  --expansion-limit 12617 --rounds 1 --no-proof`. Both runs should
  diagnose the expansion limit. A missing or mismatched ledger is
  rejected before checker rows are installed.
- Build the omission plan with `omit-pages.py PLAN TRACE OUTPUT
  --group 512`. The inputs are [granules-plan.txt](../sparse-replica/granules-plan.txt)
  and its [access trace](../sparse-replica/access-granules.log.gz).
  Use `--group 128` or `--group 16` for the other plans.
- Test the missing-page rejection by adding `--omit-touched` to
  the plan generation command and `--inherit-plan OUTPUT
  --expect-sparse-reject --only install` to the runner.
- Compare the sparse replica and the omission plans with
  `--sparse-plan PLAN --shared-replica --replica-guard late
  --dispose-packet --compare-inherit-plan PLAN512
  --compare-inherit-plan PLAN128 --serial-spans --rounds 9`.
  Use `--inherit-plan PLAN16 --dispose-packet --serial-spans
  --rounds 9` for the smaller-range series.
- Generate the replacement plan with `hybrid-plan.py PLAN TRACE
  OUTPUT`. For the first comparison use `--sparse-plan PLAN
  --shared-replica --replica-guard late --dispose-packet
  --compare-inherit-plan OUTPUT --hybrid-inherit --serial-spans
  --rounds 9`. For the two-arm repeat use `--inherit-plan OUTPUT
  --hybrid-inherit --dispose-packet --rounds 24 --no-proof`.

Pin the runner to CPUs 0–7. Add `--data-pages --only install`
for a separate mapping probe. Disable core dumps when reproducing
the older deliberate audit stops.
