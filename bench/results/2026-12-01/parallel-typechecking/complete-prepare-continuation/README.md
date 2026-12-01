# Continue the Blot2 complete worker into prepare

One worker now checks `complete` and then resumes with `prepare`
in its private checker state. The coordinator installs `initOpen`
and `complete` through the existing path. It checks `prepare`
in order and uses the third packet as a diagnostic. At the two
shared symbols that previously needed synthetic root versions,
the actual root lists match at entry and exit.
[Matched continuation runs](delta-paired.json.gz) · [Raw trace](delta-paired.log.gz)

## Publish two immutable results from one worker

The worker's first receipt copies rows from `complete` before
it mutates its checker for `prepare`. The two receipts use separate
packet buffers, ownership records and readiness signals. The
first packet keeps the existing ordered installation. The parent
continues to the ordinary `prepare` call while the worker runs.
At that call it records packet readiness and compares the root
inputs and outputs against the ordered check. It reaps the
worker after the call and continues ordinary compilation.

On frozen Blot2, the worker checks 646 further body entries after
`complete`. On entry, symbol 4817 has three roots and symbol 3312
has 57. On exit, the lists contain three and 96 roots. The
ordered check has the same values and ordering in all four
comparisons. The whole worker body grows 60,670 node rows and
323 specialization rows. The ordered body grows 59,049 and 314.
Those row counts require an allocation map and a full ordered
state audit before adopting the third receipt.

The existing union of standalone worker accesses rejects the
continuation after the first two installs. Recording cumulative
accesses from the continuing worker adds 14 pages to the
required union. The revised guarded launch completes and
reproduces the expected Wasm and warnings.
[Initial guarded rejection](smoke.log.gz) · [Access trace](access.log.gz) ·
[Working guard plan](guarded.txt) · [Guarded run](guarded-smoke.json.gz)

## Encode only the changes since complete

The first version retains the launch preimages and encodes a
cumulative third packet. The incremental version seals
`complete` first, then resets change tracking against the
worker's current arrays. It serializes only the edits and appends
since `complete`. The worker retains the actual root lists
and specialization namespace from the previous check in both
variants.

| Seven matched inherited-page runs | Cumulative | Incremental |
| --- | ---: | ---: |
| Third packet size | 28.56 MB | 10.15 MB |
| Time from complete packet to prepare checking | 1.22 ms | 4.61 ms |
| Encode the prepare packet | 14.05 ms | 5.00 ms |
| Third packet after demand | 27.12 ms | 23.11 ms |

Encoding drops by 9.03 ms at the paired median. Starting the
next body takes 3.45 ms longer and the packet arrives 3.60 ms
earlier at the paired median. The experiment still runs
ordered `prepare` and waits for the worker after it, so the
packet timings isolate placement and availability. They do
not measure cold speedup from installation.
[Matching roots and packet sizes](summary.json)

## Overlap the first encoder with the continuing check

After `complete` returns, a packaging process receives its
copy-on-write snapshot. It writes the `complete` packet while the
original worker resets its tracker and begins `prepare`. The two
processes publish into distinct buffers. The worker reaps the
encoder after publishing the incremental result. The revised
tracker preserves the launch guards when it switches epochs.

| Seven matched guarded launches | Serial encoding | Overlapped encoding |
| --- | ---: | ---: |
| Complete return to prepare checking | 17.95 ms | 8.83 ms |
| Check prepare in the worker | 28.22 ms | 34.87 ms |
| Third packet after demand | 28.98 ms | 18.87 ms |
| Ordered prepare body | 18.57 ms | 18.77 ms |

The packet arrives 9.82 ms earlier at the paired median.
The two selected root lists match at entry and exit in every
pair. None of the third packets are ready at demand. With
overlap, median readiness is roughly when the ordered body
has already finished, before paying for relocation.

The six install checks at 1, 4 and 8 jobs match checked IR, Wasm64
and all four warnings. Those runs install `initOpen` and `complete`
and receive the diagnostic third packet. The two ordered audits
also pass for the prior checkpoints with their ordinary receipt path.
The third packet remains outside the installation path.
[Overlap timings](overlap-paired.json.gz) · [Output proof](overlap-proof.json.gz)

Starting at cuts 548343 or 548388 still lets the coordinator
install `complete`. The continuing check reports that a recursive
cycle requires recursive declarations, so the third receipt is
rejected and the ordered result remains available. Smoke runs
at cuts 660701 and 662865 publish the third packet with matching
tracked roots. They arrive 19.8 and 17.1 ms after demand in those
runs, respectively. These alternate cuts use inherited pages.
[Earlier rejection](earlier-smoke.log.gz) ·
[660701 trace](launch-660701.log.gz) · [662865 trace](launch-662865.log.gz)

The immediate option is to reduce the roughly 9 ms from
`complete` returning to the start of `prepare`. Even removing
that whole interval would leave about 10 ms of lateness in the
guarded series, plus installation. A larger option is to resume
`prepare` at a smaller ordered dependency boundary so more of
its checks can run concurrently with `complete`. That requires
publishing canonical body or specialization identities and root
versions at the boundary, with an ordered audit of the full
relocated delta. The present experiment identifies the root
values that can carry forward and the limit of putting the
whole second check behind the first.

## Reproduce

Start from the rebuilt-index C and runner in the
[prefix-cost experiment](../prepare-prefix-cost/README.md).
The input C SHA-256 is
`0d399c7a825d6bdc51d120cb3758cf91656d81fbab63af5893fa47ff999d96e2`.
Apply `continuation.py`, followed by `delta.py`, `overlap.py`
and `guard-delta.py` for the later modes. Apply `run.py`,
`delta-run.py` and `overlap-run.py` to successive runners.
Build with Clang 23.1.5 using
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the frozen inputs and inherited check wrapper with
`--launch 9854 --index-bounds --early-ownership --continue-prepare
--plain-output`. Retain the default `complete` target.

- For the inherited-page comparison stop at the delta transforms.
  Use `--compare-continuation --rounds 7 --no-proof`.
- Generate the access inventory at that step with `--only install
  --worker-access --write-inventory`. Merge it with the original
  `prepare` inventory and run the previous plan generator
  with `--dirty-minimum 512`. The resulting plan is `guarded.txt`.
- For overlapping encoding use the final C and runner with
  `--dual-hybrid-plan guarded.txt --mirror-guards --mirror-pages
  --shard-mirror-copy --continued-delta`. Add
  `--compare-encode --rounds 7 --no-proof` for timings or
  `--overlap-encode --rounds 0` for the proof.
- For other launch cuts run the overlap flags with inherited pages,
  `--only install`, and the selected `--launch`.
- Run `analyze.py RUNS OUTPUT delta-paired guarded-smoke
  overlap-paired --overlap-series overlap-paired` for the summary.
