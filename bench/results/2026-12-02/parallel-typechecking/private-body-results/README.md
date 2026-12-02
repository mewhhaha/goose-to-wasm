# Keep speculative body results out of the syntax table

The source checker now has an experimental worker path that reads shared
syntax and writes checked rows to disjoint result slices. On frozen Blot2
it publishes 107 prefixes and commits seven complete bodies, including
three that resume after a qualified call. These counts match the existing
in-place worker modes. Checked IR, direct Wasm64, and the four ordinary
warnings match at one, four and eight jobs.
[Output and adoption matrix](proof.json).

## What workers share

The earlier portable batch writes typed fields into exclusive windows of
the program's node table, then rolls back rejected results. The private
mode gives each worker the existing const syntax view and an empty mutable
node slice. Types, symbols, and declaration scopes stay shared and
read-only throughout both dispatches. Each body records typed fields in
relocation order and uses a worker-local index to read its own bindings.
Invalidating an open statement drops its private index entries and
truncates the existing relocation and event counts.

The coordinator reserves result capacity before dispatch. The native
compiler uses its existing grow primitive, so only rows the workers write
are touched. The initial prototype initialized every possible result row
and spent 4.55 ms preparing prefixes in one Blot2 run, versus 1.71 ms for
that executable's in-place mode. The reservation change removes the eager
initialization. The portable fallback gives the array its normal length
and initializes rows in ordinary Goose.

For prefixes, the coordinator copies only completed rows into the
existing prefix publication buffer. Those rows enter the program at
ordinary body entry. For continuations, the worker reconstructs its
private index from the retained relocations after the coordinator resolves
the qualified name. Rejected bodies never need to undo program writes.
Completed bodies use the existing depth-first publisher and allocation
order. The coordinator materializes their typed fields after the second
dispatch. Both modes are opt-in and apply to cold builds.

## Verified coverage

| Private mode on frozen Blot2 | Candidates | Work accepted in order |
| --- | ---: | --- |
| Prefix | 3,632 | 107 prefixes, 327 nodes |
| Continuation | 110 | Seven bodies, including three resumed |

Both continuation paths suspend 19 bodies, resolve 17, and retain
28 checked nodes. They decline two unavailable callees before
resuming. All 22 comparisons in the output matrix match the pinned
Wasm and checked IR hashes, including warnings. Both outputs are
generated directly by the compiler.

The existing targeted witnesses also pass with each private mode.
They compare 100 outputs and diagnostics across checked IR, Wasm64,
and native C. The cases include nested calls, generic calls,
overloads, warnings, and scope restoration after an unsupported
statement.
[Prefix witnesses](prefix-publication-witness.json) ·
[Continuation witnesses](continuations-witness.json).

The standard qualification reached a compiler fixed point. Both
conformance gates report zero unexpected failures, all 54 native
checks pass, and 10,061 corpus output and diagnostic comparisons
match the previous compiler. The unit suite passes 198 of 199
tests with one optional skip. The initial qualification placed
its executable outside the worktree and missed runner discovery
and the local virtual environment. The successful run uses an
output directory within the worktree, the repository's virtual
environment, and its host binaries on `PATH`.
[Qualification report](qualification.json).

## Timing

The phase screen rotates five arms for seven rounds. Preparation
of prefixes takes 1.95 ms in place and 2.52 ms with private rows at
the medians. Previous serial timing put the corresponding 107
published prefixes at 0.057 ms. The full phase runs see substantial
host contention. They establish the cost and coverage of the
publication boundary without a reliable end-to-end gain.
[Instrumented rounds](phase.json) ·
[Serial prefix cost](../../../2026-11-30/parallel-typechecking/prefix-publication/audit.json).

All 55 plain outputs and warning streams match. The 11-round cold
comparison uses the same executable for every arm.

| Private mode and comparison | Paired wall change | Resampled interval |
| --- | ---: | ---: |
| Prefix vs in-place prefix | −6.88 ms | −140.19 to +56.00 ms |
| Continuation vs in-place continuation | +61.47 ms | −123.00 to +108.40 ms |
| Continuation vs ordinary | +58.00 ms | −93.06 to +210.35 ms |

Other host work varied during these runs. Private rows are a
correctness and storage result. A repeatable cold speedup remains
unverified.
[Cold rounds](cold.json).

## Where wider batches stop

The diagnostic compiler records the first rejected operation for each
prefix candidate. It emits the same Wasm and warnings. Matching the
function IDs to the earlier serial trace finds 2,986 of 3,632 bodies.
Their complete body-expression and argument phases total 54.23 ms.
This is a cost reference from the earlier compiler run.

| First rejection | Candidates | Bodies in the serial trace | Complete body and argument time |
| --- | ---: | ---: | ---: |
| Call with a member receiver | 489 | 435 | 11.32 ms |
| Call with a name receiver | 752 | 517 | 8.66 ms |
| Name binding outside the worker's supported types or scopes | 1,010 | 888 | 14.67 ms |
| Local declaration shape | 274 | 249 | 6.12 ms |

Two representative call cases are `dependency_consumer.ownBytes`
and `check_factory.checkEngine`. One takes a method receiver, and
the other starts with a call to `resetWithState`. The current prefix
mode stops at every call. `zig_project_server_loop.dispatch` and
`project_check_module.checkModuleBody` stop at bindings in
expressions using non-scalar parameters. Those signatures expose
references or aggregates that the portable worker currently cannot
read as expression bases.

The call and binding groups account for 34.64 ms of the measured
candidate work. The table counts entire body and argument phases
around the first rejection, so 34.64 ms is an upper bound even before
dispatch, validation, and other unsupported operations. Preparing
private rows creates a place to hold later checked regions. To
reach these groups, workers need to consume immutable typed
parameters and suspend at ordinary calls while the coordinator
publishes specialization and flow effects. The narrow next test
can start with receiver and argument checking in the named call
cohort. A wider design would let the full checker use worker-local
types, nodes, and effect rows and publish canonical IDs at demand.
Neither cost reduction has been measured.
[First rejection groups](rejections.json) · [Raw trace](rejections.log.gz) ·
[Earlier serial intervals](../../../2026-11-30/parallel-typechecking/continuations/trace-round-2.tsv.gz).

The [call operand follow-up](../call-operands/README.md) validated worker
plans on 46,290 actual operands and found no repeatable speedup.

## Reproduce

Use the frozen `blot` tree and stdlib from the
[parallel checker campaign](../../../2026-11-30/parallel-typechecking/README.md)
at the same location so diagnostic paths hash consistently. Emit
`selfhost/main.goose` as native C with the preceding prefix compiler
and `--target native -O2 --jobs 1`. Build that source with Clang 23.1.5
using `-std=gnu11 -O2 -Wno-parentheses-equality -pthread -lm -ldl`.
The generated C hash begins `9ef2d8b5ce90`. The executable hash
begins `0c4006c376a6`. The compiler used to emit it has hash
prefix `fa916cfea4a0`.

```sh
taskset -c 0-7 python3 "$study/measure.py" "$compiler" "$blot" "$stdlib" "$tmp/proof.json" --proof
taskset -c 0-7 python3 "$study/measure.py" "$compiler" "$blot" "$stdlib" "$tmp/phase.json" --stats --rounds 7
taskset -c 0-7 python3 "$study/measure.py" "$compiler" "$blot" "$stdlib" "$tmp/cold.json" --rounds 11
```

The runner enables wide prepared bodies in every arm. It uses
`GOOSE_CHECK_BODY_PREFIXES=private` or
`GOOSE_CHECK_CALL_CONTINUATIONS=private` in the corresponding
candidate. The comparison arms select the existing mode with `1`.
The timing runs use eight jobs on a Ryzen 7 7800X3D, no compiler
cache, and direct Wasm64 `-O0`.

For the rejection trace, copy the self-hosted sources to a scratch
directory alongside links to `native/` and `bootstrap/`. Generate
the scratch `checker.goose` using
`rejections.py instrument CHECKER SCRATCH_CHECKER SITES`. Build
with the same native compiler flags. Set
`GOOSE_CHECK_BODY_PREFIXES=private`,
`GOOSE_CHECK_WIDE_BODIES=1`, and `GOOSE_CHECK_BATCH_STATS=1`.
Compile the pinned Blot2 command from the timing report at eight
jobs and gzip stderr. The report comes from
`rejections.py summarize MODEL SITES SERIAL_TRACE REGION_COST LOG WASM REPORT`,
using `trace-round-2.tsv.gz` and `region-cost.json` from the
[continuation report](../../../2026-11-30/parallel-typechecking/continuations/README.md).
The diagnostic compiler hash begins `f72854c017f`.
