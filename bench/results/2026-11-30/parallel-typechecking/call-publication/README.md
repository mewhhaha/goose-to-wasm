# Publishing worker changes from ordered Blot2 calls

Workers performed five selected callee checks in private processes. The
coordinator applied the resulting checker state and skipped its own checks
of those callees. The resulting checked IR, Wasm64 and four warnings matched
at one and eight jobs. Both publication modes increased cold build time.

The probe starts after normal call selection and specialization, just
before the callee is checked. It publishes both scalar state records and
changes to the 95 growable tables referenced by Program and Checker.
Offsets are relative to each native array, so newly mapped regions can
have different addresses in the worker. The caller resumes default
insertion, coercions and effects where it ordinarily would. Workers run
one at a time with the coordinator waiting at the call.

The selected boundaries are disjoint in the ordinary trace. Totals ranged
from 59 to 66 ms across the two traces. Calls were selected manually from
costly closures that fit the 16 MiB transfer limit per worker.

| Callee | Call node |
|---|---:|
| `effectHeaders` | 189105 |
| `loop_` | 698743 |
| `answerBatch` | 450535 |
| `collectBatch` | 450606 |
| `prepareProject` | 1028981 |

## Costs

Linux reported written pages using the soft-dirty bit. On this host,
transparent huge pages are set to `always`. The page-granularity probe
exceeded its 16 MiB limit for `tryEmitBlockedMatmulRowLoop` despite the
call taking about 1.3 ms in the first ordinary trace. Running with
per-process huge pages disabled brought that transfer down to 1.06 MB.
Comparing reported pages against the paused parent's unchanged state in
64-byte blocks emitted 0.65 MB on the default host configuration and
preserved the output. The comparison read roughly 35 MB for that call
and the complete handoff took 12.35 ms.

The two timing series below use the same frozen Blot2 input and direct
Wasm64 flags. Each series alternates a no-handoff control and its own
candidate in the same executable at `--jobs 8`, excluding one warm-up.
Both series disabled transparent huge pages for the whole process tree.
Cold deltas are paired medians. Handoff costs include setup, checking and
publication. MB is decimal.

| Transfer encoding | Timed pairs | Cold delta (ms) | Type checking delta (ms) | Worker checking (ms) | All handoff time (ms) | Bytes transferred (MB) |
|---|---:|---:|---:|---:|---:|---:|
| [Written page ranges](page-ranges.json) | 7 | +167.7 | +118.9 | 75.5 | 163.2 | 60.77 |
| [Compare written ranges in 64-byte blocks](compared-ranges.json) | 5 | +135.5 | +103.5 | 73.3 | 149.0 | 42.17 |

The compared encoding sent 33.68 MB of newly live data. It continued to
work on the default kernel settings, where one additional verification
run considered 388 MB across the five calls and sent 42.17 MB.
[Default-setting logs](diff-default.stderr) and
[single-call log](diff-single.stderr).

A separate [table attribution run](table-profile.stderr) on the default
host settings matched the Wasm64 output. Of the 41.75 MB of table data,
33.68 MB came from newly live table entries. The largest contributors were
nodes and two checker working tables.

| Table | Data sent (MB) | Newly live data (MB) |
|---|---:|---:|
| Program nodes | 13.39 | 7.01 |
| Checker integer work lists | 9.18 | 9.18 |
| Saved syntax nodes | 3.22 | 3.22 |
| Return-root list headers | 2.41 | 2.40 |
| Effect list headers | 2.08 | 2.04 |

A focused follow-up can check whether integer work lists can stay in the
worker. Their 9.18 MB of growth is about 22% of this transfer. Reclaiming
them requires preserving any list links used by the caller or later
specializations. Even eliminating the entire install phase would save
only about 15 ms in the compared timing series.

The larger design needs persistent workers and compiler-managed state.
Separating reusable append segments from changed rows would avoid
rediscovering changes through page scans and allow the coordinator to
adopt storage. A worker would still need to report which types, scopes
and callee effects it read, and the coordinator would need to publish
IDs and diagnostics in demand order. The present test measures the
cost of state transfer with the coordinator paused. It leaves overlap
and shared-dependency validation to the next design.

Output equality includes the full checked IR with specialization nodes
and symbol IDs in serialization order. A separate [witness](witness.json)
covered generic specialization, a default expression with a call, global
writes, and an error diagnosed inside the worker. It verified checked IR,
Wasm64, native C, and failing diagnostics at one and eight jobs. The
published-worker cases all observed a handoff. The generated compiler
change is a Linux scratch experiment.

## Reproduction

Use a scratch checkout of `542d03da0461fef1e9e3985a54dad8a3ba1fe529`.
Run [instrument.py](instrument.py) from that checkout to add the hooks,
then emit native C with the same compiler and flags as the
[private checker experiment](../private-checker/README.md). Save the
generated translation unit as `compiler.c` and copy [delta.c](delta.c)
beside it. Run [layout.py](layout.py) to resolve the generated record
layouts and produce `linked.c`. Compile with Clang 23.1.5 using
`clang-23 -std=gnu11 -O2 linked.c -lm -ldl -pthread -o goosew`.

On the [frozen inputs](../README.md) run [measure.py](measure.py) under
`taskset -c 0-7 python3 no-thp.py python3 measure.py` with
`--calls 189105,698743,450535,450606,1028981` and the matching compiler,
entry and stdlib paths. Use `--compare-pages --rounds 5` for the compared
encoding. The first series used the page-only predecessor. Reverse
[compare-pages.patch](compare-pages.patch) on the scratch `delta.c`
before generating `linked.c` and pass `--rounds 7` for that series.
The initial compatibility checks used the same executable as each timing
series. [Witness script](witness.py) creates its own input and runs on the
default host settings.

To check the five calls at the host default, use the same call list in
`GOOSE_DELTA_CALLS` and set `GOOSE_DELTA_COMPARE_PAGES=1` without the
`no-thp.py` launcher. [no-thp.py](no-thp.py) uses a process-local Linux
setting.

To reproduce per-table attribution, run [table-profile.py](table-profile.py)
after generating `linked.c` and compile its `profile.c` with the same
Clang flags. Use the default host settings and compared encoding. The
profile executable had SHA-256
`dc2f1b5ffa4ba2495702f394feaabaa6c8e2cca234a216ba0bef39e69003037c`.
The original larger selection also included the call to `lower`, which
hit the cap, and the nested call to `tryEmitBlockedMatmulRowLoop`, which
was already checked inside one of the selected closures. [Selection run](over-limit.stderr).
