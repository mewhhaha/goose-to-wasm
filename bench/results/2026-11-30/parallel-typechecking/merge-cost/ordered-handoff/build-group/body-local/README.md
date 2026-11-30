# Give the Blot2 build body independent append storage

The third Blot2 handoff can now install the actual `build` check
after `initOpen` and `complete` from the exact ordered input.
Ten checker arrays put new rows in file-backed worker storage.
The coordinator maps those pages at their canonical offsets and
applies the smaller prefix patch. The early variant still needs
a deadline and state proof before it can replace ordered `build`
checking on the parallel path.

The frozen entry, stdlib and direct Wasm64 settings are the same as
the [two-checkpoint experiment](../../body-publication/README.md).
The lease uses Linux process snapshots and Clang 23 `-O2`.
The runner pins CPUs 0–7 and emits Wasm64 at `-O0` without a
compiler cache or a Wasm host.

## What the actual body changes

The ordered call is 1038519, which checks function 1034809.
The original 16 MiB delta packet exceeded capacity and fell back.
A 64 MiB reservation lets the lease install after the first two
handoffs. The result sends 19,261,057 bytes of row data, including
16,351,337 bytes in newly live rows. Node growth and mutations
contribute 6.9 MB. The next largest payloads are integer work,
saved syntax, effect lists, and return-root indices.

None of the changed tables moved. An experimental comparison of
moved arrays by logical row sends the same bytes on this workload.
[16 MiB fallback](ordered-cap.log) ·
[Table inventory](9854-ordered-range.log.gz) ·
[Moved-prefix trial](9854-ordered-prefix.json.gz).

## Map the rows allocated by the body

The worker maps whole pages beyond the inherited live prefix into a
file it shares with the coordinator. A boundary page stays in the
row packet. After the worker exits and the coordinator validates
packet bounds, it privately maps the complete new pages at their
canonical table offsets. Later writes follow normal copy-on-write
rules. The installation can also copy the same bytes from the file
if the new mapping fails.

At eight jobs the installed handoff transfers about 14.3 MB through
these mappings. The record packet falls from 19.4 to 5.1 MB. The
body appends 850 need-frame entries in the ordinary comparison.
These entries include additional type and member checks, as well as
function checks.

The [verification matrix](verify.py) compares lengths, widths and
content fingerprints for all 95 tables after `build`. All eight
rows match between the ordinary at-demand check and the shared-tail
lease, including the specialization records and effects. The frozen
checked IR, Wasm, and diagnostics also match at jobs 1, 4 and 8.
The instrumented executable passes all 10,061 ordinary-path
output and diagnostic comparisons with the earlier executable.
[Ordinary state](proof-span.json.gz) ·
[Installed state](proof-ordered-tails.json.gz) ·
[Ordinary-path equivalence](equivalence-summary.json).

Nine matched rounds use the same executable. The two lease modes
install the first two checkpoints and then install `build` at
demand. All 27 cold compiles produce the expected Wasm and warnings.

| Mode | `build` packet | Encode | Apply | `build` lease | Paired cold change from ordinary |
|---|---:|---:|---:|---:|---:|
| Range records | 19.42 MB | 21.2 ms | 4.9 ms | 76.7 ms | +104.9 ms |
| Shared tails | 5.09 MB | 12.1 ms | 2.9 ms | 63.5 ms | +28.8 ms |

Phase values are medians, while cold changes are medians of
within-round differences. The smaller lease still runs after demand,
and the full compile stays slower. The ordinary cold median is
2,000 ms in this series. [Matched comparison](tails-paired.json.gz).

## Start the next worker before encoding complete

The prospective `build` worker starts from `complete`'s local
checker image as soon as the check finishes. The second worker can
encode its packet at the same time. The coordinator installs those
first two packets and checks `build` in order. The descendant stages
its own body-only packet for timing. The staged IDs belong to the
descendant's checker image.

At launch 9854 the descendant adds a recursive-cycle diagnostic.
Forwarding the ordered `solveObligationsPublic` result by stable
declaration, with its two effects, removes it. At launch 548343
the same forwarded result removes one of two diagnostics. At
663201 no matching result is published after launch and one
diagnostic remains.
[First diagnostic](diagnostic-9854.json.gz) ·
[Forwarded result](solver-9854.log.gz) ·
[Earlier launch](solver-548343.log.gz) ·
[Later launch](solver-663201.log.gz).

Even the diagnostic-free 9854 sample revisits 1,738 need-frame
entries against 850 at the ordered call. Three additional runs
reproduce those counts and the clean descendant diagnostics.
The early check takes 88–102 ms and its packet arrives 73–90 ms
after ordered demand. Ordinary `build` finishes 27–31 ms after
demand in the same executions. [Three repeats](solver-repeat.json.gz).

The declaration trace finds 876 extra source-backed frame entries
in the descendant. All 785 source-backed ordered entries have a
matching origin. The biggest subtree without an ordered counterpart
is `emitInstance`, with 668 entries. The ordered checker has
already completed it before the `build` call. Selecting it as a
second published callee reaches the current effect-packet gate,
which accepts globals and formal parameters. The earlier effect
inventory identifies a local root owned by a specialization of
`some`. The receiver also needs to handle `emitInstance`'s enum
return. [Frame attribution](frame-summary-9854.json) ·
[Emitter gate](emitter-9854.log.gz) ·
[Effect inventory](../../../../cycle-dependency/effect-roots.json).

Sharing new pages saves 13 ms at the median for the exact lease.
An incremental experiment can skip some of the remaining prefix
comparisons, bounded by 12 ms of shared-tail encoding time. The
early descendant still needs to avoid substantially more
rechecking. Forwarding the 668-entry emitter subtree gives the
larger design a specific test. The worker needs to resolve the
effect root by its enclosing specialization and local slot,
validate its type and return type, and keep the result's checked
body state available for ordered installation.

The [December 1 follow-up](../../../../../../2026-12-01/parallel-typechecking/emitter-handoff/README.md)
implements the result exchange for the emitter and two more callees,
and measures earlier launches inside the `complete` worker.

## Reproduce

Generate the C and runner from the
[packet work experiment](../../body-publication/README.md#reproduce).
Apply `local-delta.py`, `descendant.py`, `shared-tail.py`,
`local-audit.py`, `solver-input.py`, and `frames.py` in order to the C.
Apply `run.py`, `tail-run.py`, and `frames-run.py` in order to the runner.
Build with the same Clang invocation.

Use the inherited frozen inputs and common two-worker flags
with `--copied` in place of `--freeze`. This preserves private
appends in the first two workers. Add
`--spec-prefix --body-publication --pack-split --launch 9854`.

- `--build-capture ordered-range` enables the ordinary body delta.
  Add `--compare-build-tails --no-proof --rounds 9 --plain-output`
  for the three-arm comparison.
- `--build-capture span --build-hash --rounds 0 --plain-output`
  records the ordered fingerprints. Repeat with
  `--build-capture ordered-tails` for the installed proof.
- `--build-capture descendant --only install` records the early
  body diagnostic. Add `--descendant-tails --exchange ready:1162775`
  to give it the ordered wrapper and shared tail backing.
- Add `--build-frames` to that descendant run and apply
  `frame-summary.py TRACE REPORT` for declaration attribution.
  Use `--exchange ready:1162775,1376974` to probe emitter reuse.
