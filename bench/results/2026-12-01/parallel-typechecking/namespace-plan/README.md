# Stage Blot2 namespace fields, token text and identifier indexes

The third worker now reproduces every inherited node change at both
tested Blot2 launch points. Its newly allocated text, token rows and
identifier hash table also match the ordered checker. These are staged
predictions. The coordinator still runs the ordered body.

The frozen Blot2 and stdlib inputs, Clang 23 `-O2` build and copied
worker setup are the same as the
[append-row experiment](../type-symbol-plan/README.md). Cold timing
runs `goosew` directly to write Wasm64 at `-O0` with eight jobs and
the same affinity as the previous build.

## Distinguish namespace tokens and lexical scopes

The prior experiment's inherited-node merge stopped at `Node.scope`.
The parser writes a namespace token there, including on names,
members and literals. The checker overwrites it with a lexical scope
when visiting an expression. The same field can have different
meanings in the two versions of an inherited node. See
[parser rebasing](../../../../../selfhost/parser.goose#L1245)
and [expression checking](../../../../../selfhost/checker.goose#L7316).

The trace samples confirm that the unresolved launch values are
outside the launch scope arena. Their canonical token is an identifier
spelled after `namespace` or before `::`. The probe treats an
otherwise unrepresentable scope as a token only after checking that
spelling in the coordinator's token table. Values in the lexical
arena use the existing translation. This guard covers the tested
inputs. An install path also needs a rule for namespace token IDs
that overlap the lexical range.
[Trace without token relocation](namespace-trace-629077.log.gz).

| Build launch | Previously matched | Now staged and matched | Unresolved |
|---|---:|---:|---:|
| 629077 | 30,806 / 41,402 | 41,402 / 41,402 | 0 |
| 325635 | 30,256 / 40,688 | 40,688 / 40,688 | 0 |

All inherited patches and the 80,625 node, type and symbol appends
match the ordered result under the existing symbol chain exclusion.
All 14 output matrix rows match the pinned values, including checked
IR, diagnostics and Wasm at one, four and eight jobs.
[Earlier launch](namespace-validated-629077.log.gz) ·
[Later launch](namespace-validated-325635.log.gz) ·
[Output matrix](namespace-proof.json.gz).

Seven paired cold runs put the median change in preparation time
from the namespace repair at −0.23 ms. The repaired arm spends
19.8 ms planning and 20.1 ms waiting at the median. Its ordered
body takes 23.8 ms. The cold compile remains 122.3 ms slower
at the paired median than the ordinary arm.
[Paired namespace timing](namespace-timing.json.gz).

## Stage token text and identifier order

The ownership plan assigns text byte offsets. The candidate then
uses previously paired tokens to identify already present spelling
ranges. It excludes 2,507 duplicate bytes at the earlier launch and
2,050 at the later launch. Both predict the 4,916 new bytes in the
ordered text table.

For each of the 548 new tokens, the projection relocates source
spans and identifier links. It rewrites generated spellings with
their canonical node IDs before rebuilding identifier hashes, then
replays the token interning in canonical order. The staged text
bytes, full token rows and the identifier table all match, including
the final count of 2,693 occupied entries.
[Earlier text projection](text-629077.log.gz) ·
[Later text projection](text-325635.log.gz).

The same staged text and indexes match in all 12 applicable
output matrix rows at one, four and eight jobs. The identifier
count differs between IR and Wasm runs. Each matches its own
ordered check. [Staged output matrix](staged-proof.json.gz).

## Separate staging and comparison time

Nine rotating rounds use the same executable for copied staging,
in-place compaction and a copied arm with the post-check comparison
disabled. All 45 runs emit the pinned Wasm bytes and diagnostics.
These runs include compiler statistics. The ordered body runs in
every arm.

| Early arm | Median wait | Median planning | Median ordered check | Median comparison |
|---|---:|---:|---:|---:|
| Copied staging | 26.1 ms | 20.7 ms | 25.1 ms | 21.2 ms |
| In-place staging | 20.0 ms | 20.4 ms | 24.7 ms | 21.2 ms |
| Copied staging without comparison | 24.8 ms | 21.1 ms | 25.2 ms | Below 0.1 ms |

In-place compaction removes a second buffer for the staged append
rows, with a paired median planning change of +0.06 ms. The elapsed
paired planning times varied in both directions.

Removing the comparison saves 21.2 ms in that stage at the paired
median. The same arm still costs 71.5 ms more in type checking
excluding lifetime analysis, and 100.4 ms more in full cold wall
time, versus ordinary checking at the paired median. Even removing
the full 25 ms ordered body would leave a large gap at the current
handoff cost. [Rotating timing and hashes](staged-timing.json.gz).

## Reuse the worker's old node reads

The worker already reads old rows when finding changes. Keeping the
bytes from that read avoids rereading the paused launch image once
per changed range. The earlier packet still carries the same 2.65 MB
of old nodes. The read-reuse arm makes zero additional reads for
that payload versus 5,113 at the median in the seven-round control.
All 14 output matrix rows match, including the applicable staged
row comparisons.
[Capture output matrix](capture-proof.json.gz).

From worker body completion to publication, the paired median
change is −3.2 ms across all seven pairs. One control packet
contains repeated checking after a peer miss, described below.
Removing that entire pair changes the estimate to −2.4 ms in
six like-for-like pairs. Four of those six favor read reuse.
Cold compile timing still favors ordinary checking.
[Capture timing](capture-timing.json.gz).

## Check how much of the remaining state can be placed

Running the same ownership planner across all 21 table-backed
domains gives the exact append counts for 14 at both launches.
Counts alone leave row contents and indexes unverified. For five
domains the probe reuses the native installer's row codec with the
early worker's proposed IDs. Every tested row matches at both
launches.

| Domain | Appended rows checked |
|---|---:|
| Specialization bindings | 491 |
| Binding work | 5,247 |
| Operation function IDs | 65 |
| Return roots | 2,347 |
| Specializations, excluding hash and index links | 411 |

The specialization comparison covers the original, symbol, binding
start and binding count in order. The hash and index links still
need to be rebuilt. The earlier launch also proposes 61,815
excess integer-work rows and 1,506 excess effect rows. The later
launch proposes 27,180 and 771 excess rows respectively.
[Earlier inventory](inventory-629077.log.gz) ·
[Later inventory](inventory-325635.log.gz) ·
[Earlier row comparison](values-629077.log.gz) ·
[Later row comparison](values-325635.log.gz).

The ordinary path of the timing compiler matches all 10,061 usual
equivalence cases. [Equivalence summary](equivalence-summary.json).

## Reject a plan with a missing peer result

The fifth read-reuse control round shows that a successful Wasm
hash can conceal a failed projection. Its analysis receipt at
token 1134708 was published 3.4 ms after the worker's nonblocking
read. The worker checked 1,305 bodies instead of 1,041. The proposed
append counts, inherited patches and some text and token rows
differed from the ordered result. The ordered check still produced
the pinned output. [Raw timing trace](capture-timing.log.gz).

A probe now checks the worker's requested receipts before preparing
its tables. It can wait a bounded time when the producer has started
checking the requested body. If a requested receipt is rejected or never
applied, the coordinator uses its ordinary check.

A controlled delay after the analysis request reproduces the
failure. With a 3 ms hold, the nonblocking path rejects the plan and
the bounded path receives the result after 3.1 ms and reproduces
all the audited rows. With a 22 ms hold and a 12 ms wait limit, the
bounded path also rejects the plan. All three Wasm and diagnostic
hashes match the pinned values.
[Nonblocking fallback](peer-trywait.log.gz) ·
[Bounded wait](peer-bounded.log.gz) ·
[Timeout fallback](peer-timeout.log.gz).
The guarded path also matches pinned output across the 14-row
matrix at one, four and eight jobs. All 12 applicable staged
projections agree. [Guarded output matrix](peer-proof.json.gz).
The guarded compiler's ordinary path also matches all 10,061
equivalence comparisons. [Guarded equivalence](guarded-equivalence.json).

## Remaining work

The incremental path is to project the remaining durable state and
use the existing native installer behind the receipt guard. That
provides a direct test of skipping this ordered body with the exact
same output. The maximum saving from this body is about 25 ms before
installation costs. The comparison-free timings show that the
current surrounding overhead would still exceed that saving.

The longer path is to separate call-local work lists from durable
checker state and schedule larger groups from a shared declaration
snapshot. The earlier packet carries about 3.3 MB of appended
integer and binding work. Reclaiming scratch at the body boundary
already reduced those tables in a separate experiment. Combining
that representation change with canonical publication would reduce
the copied state and let the next worker begin sooner. It requires
auditing which lists can escape and preserving canonical effect and
specialization order. A cold speedup remains an estimate until the
worker replaces ordered checking in the benchmark.
[Earlier scratch experiment](../../../2026-11-30/parallel-typechecking/persistent-checker/README.md#reclaiming-checker-scratch).

The [next experiment](../scratch-handoff/README.md) discards the
call-local list suffix and installs the trimmed body at demand.

## Reproduce

Start with the changed-field merge C and runner from the
[previous experiment](../type-symbol-plan/README.md#reproduce).
Apply `namespace.py`, `text.py`, `compact.py`, `retiming.py`,
`inventory.py`, `capture.py`, `plain.py` and `peer.py` in order
to generate the successive C variants. Apply `run.py`,
`text-run.py`, `compact-run.py`, `retiming-run.py`,
`capture-run.py` and `peer-run.py` in order to the runner.
Compile each C variant with the same Clang invocation.

Use the earlier launch and allocation flags, including
`--project-rows --project-prefix --prefix-changed-fields`.
Add `--prefix-namespace` for namespace IDs and `--project-text`
for staged text and tokens. Use `--compare-prefix-namespace`
in place of `--prefix-namespace` for its seven-round comparison
with `--compare-extra-launch 629077 --no-proof --plain-output`.

With the retiming variant, use `--compare-stage-inplace
--compare-no-post-audit --compare-extra-launch 629077 --no-proof
--rounds 9` for the diagnostic timings with compiler statistics.
With the capture variant, use `--compare-retain-node-base
--compare-extra-launch 629077 --no-proof --rounds 7 --plain-output`.
Use `--retain-node-base` for the optimized solos and the output
matrix. Add `--all-append-domains` to the inventory and native
row codec variants.

For a receipt solo use `--only install --build-launch-call 629077
--retain-node-base --all-append-domains --require-build-peers`.
Add `--test-peer-delay-us 3000 --expect-peer-reject` for the
nonblocking test. For the bounded test replace
`--expect-peer-reject` with `--peer-wait-us 12000`. For the timeout
run use `--test-peer-delay-us 22000 --peer-wait-us 12000
--expect-peer-reject`.
