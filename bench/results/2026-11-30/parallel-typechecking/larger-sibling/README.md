# Checking a larger Blot2 sibling ahead of demand

An early check of Blot2's `compile` call includes all 47 ordered
specializations in the same relative order and all the ordered body
entries when identified by source site. It also performs checks already
done by the predecessor. The speculative result stays in the worker.
The coordinator's ordinary check provides the reference and remains
authoritative.

## Sharing completed calls

The first shared dependency is stdlib `hash(u32) -> u64`.
Both checkers use the same source declaration and primitive signature.
The function type IDs differ because the signature is allocated after
the fork. The receiver now compares the declaration, function flags,
formal types, and explicit primitive result independently of that type
ID. Inferred results and nonprimitive signatures still require a shared
pre-fork type ID. Effect roots must refer to an existing global or a
formal slot with the same type. Captures and newly allocated function
declarations remain outside the admitted scope.

The mailbox handles a set of planned calls. The probe tests taking
only completed results and waiting for an in-flight result. In the
larger window, where `compile` starts ahead of `check`, the waiting
mode reused 12 of the 40 tracked calls. The worker spent a median
24.15 ms waiting, mostly on two inexpensive callees whose turn came
later in the predecessor. Taking only ready results reused zero to two
of 40 calls in three timed samples.
[Measurements](multipeer-first.json.gz) and [logs](multipeer-first.log.gz).

Waiting reduced the worker's body entries from 1,004 to 990. Ordinary
checking visits 909. The smaller `answerBatch` and `collectBatch`
witness still reused its dependency and matched its 242 ordered body
entries. Wasm64, checked IR, and warnings match the frozen reference
across one and eight driver jobs. These output checks use the ordinary
coordinator path after the worker probe.

## Choosing the boundary

The [ordered call trace](ordinary-boundaries.log.gz) guided a
[12-window sweep](windows.json.gz) using the same native executable on
frozen Blot2. Launching before `check` leaves about 35 ms between worker
completion or ordered demand and the end of the ordinary `compile`
check. That is a ceiling before publication, measured on runs that
execute both checks. Launching after `check`, before `lower`, gives
about 13 ms. The later window reduces extra specializations from 39
to two.

| Window and dependency mode | Worker body entries | Added specializations | Ordered body sites absent | Extra body entries by source site |
|---|---:|---:|---:|---:|
| Early, trace | 1,004 | 86 | 0 | 95 |
| Early, wait | 990 | 86 | 0 | 81 |
| Late, trace | 959 | 49 | 0 | 50 |
| Late, wait | 938 | 49 | 0 | 29 |
| Ordinary | 909 | 47 | 0 | 0 |

The late wait mode reused 20 calls in the audit. Its 16.3 ms of waits
used up the available overlap in that sample. No window was timed
with the worker replacing the larger serial check.

## Matching work across allocation orders

Of the 39 extra specialization descriptors in the early worker,
37 match those added during `check` by source declaration and
rendered bindings. The two remaining descriptors match `lower`.
For the early and late windows, filtering out extra descriptors
leaves all 47 ordered descriptors in exact sequence. This is a
rendered comparison, useful for locating candidate duplicate records.
It does not establish equality of their typed rows or side effects.
[Specialization audit](specialization-audit.json.gz) and [log](specialization-audit.log.gz).

The 11 apparent missing body entries were aggregate-operation
functions. The compiler generates their name suffixes from the node
allocation counter. The worker and coordinator both checked all
11 source sites with the same operator. Their token IDs differ by
four distinct offsets in the late window, so a uniform rebase cannot
restore the ordered IDs. The [source-site audit](source-site-audit.json)
and [token mapping](operation-relocation.json) reproduce this at both
job settings. A join needs to rebuild the generated names using the
ordered node IDs. [Source-site log](source-site-audit.log.gz).

An independent [late-window capture](late-capture.json) verified
each generated name. Regenerating the 11 suffixes with the ordered
node IDs produces the exact ordered spelling. The
[early-window capture](early-capture.json) reproduced the same result.
These captures also show that the current whole-row journal cannot
carry the larger result. The late worker changes 189,296 pre-existing
node rows. Encoding their row index and both 64-byte images would
take 24.99 MB for those edits alone, above the 16 MiB probe limit.
Encoding just the changed fields would use 8.35 MB for the same edits,
before appends and other tables. This is size accounting from the
captured rows.

The next bounded experiment is to publish the later window without
waiting on cheap duplicate callees. Use the two shared specialization
keys to locate their rows and test discarding those rows against a
separate ordered capture. The smaller window offers about 13 ms
before installation, so validation and relocation must fit well
below that. The larger path needs ownership of generated rows by body,
semantic specialization keys, and ordered assignment of node and token
IDs. A worker with private arenas could reuse ready dependency results
and carry duplicate records to the join without blocking on them.
That requires changes to checker storage beyond the existing fork
journal.

## Reproduction

Use the [callee-exchange build](../callee-exchange/README.md) from
`17d404e`. Copy [multipeer.py](multipeer.py) and [peer.c](peer.c)
into its scratch directory. Run `multipeer.py` before `instrument.py`
and `exchange.py`. Emit C at `-O2 --jobs 1` with the verified
emitter from the [private-checker experiment](../private-checker/README.md).
Generate the native layouts and wrappers in the earlier order.
Compile `lookahead-compiler.c` with Clang 23.1.5 and the prior flags.
The first executable's SHA-256 starts with `93db4df0`.

Run [measure-many.py](measure-many.py) under `taskset -c 0-7`
on the [frozen Blot2 and stdlib inputs](../README.md). Pass
`--old-trace ../persistent-checker/lookahead.json.gz` from this report
directory. Use `--windows --rounds 2` for the launch sweep. The
[window log](windows.log.gz) records the full traces.

For the audit build, apply [audit-specs.py](audit-specs.py) to the
instrumented scratch sources, then re-emit and recompile. Run
[audit-many.py](audit-many.py) with the uncompressed window sweep file.
Apply [body-identity.py](body-identity.py) to the scratch `lookahead.c`
and rebuild the generated C to run [measure-origins.py](measure-origins.py)
with the specialization audit JSON. The audit and source-site executable
hashes start with `2fdb5cd8` and `6ae8c95b`.
[operation-relocation.py](operation-relocation.py) extracts the
one-to-one token pairs from the source-site log.

For the independent image check, copy the previous
[capture hook](../ordered-publication/capture.c), run
[capture-state.py](capture-state.py) against the source-site build,
and compile the resulting C with the same Clang flags.
The capture binary's SHA-256 starts with `86dc2595`. Enable
`GOOSE_RELOCATION_CAPTURE` with an existing output directory and use
the `trace` inputs from the specialization audit. Run
[capture-rows.py](capture-rows.py) with the current `layout.h`,
`operation-relocation.json`, and the Python sources from
[ordered publication](../ordered-publication/README.md). Supply
`--pair 9603:9854:660668` for the early run. The capture images stay
in the scratch directory.
