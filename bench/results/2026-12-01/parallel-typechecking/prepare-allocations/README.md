# Reuse ordered allocations for Blot2's prepare check

The `prepare` worker now projects exactly as many nodes as the
ordered checker. The audit still finds differing node bytes, so this
larger body remains in diagnostic mode. The two existing checkpoint
installs continue to pass their ordered audits and output matrix.

## Pair pooled equality helpers

The [capture projection](../worker-overlap/README.md#check-a-larger-boundary-inside-the-server-build)
started with 269 extra nodes. Its first divergent append was an
equality helper for inherited record type 14201. The coordinator had
already allocated the same operation with the same two operand types.
Both functions had the same exclusive preparation and check shapes.
The ownership key rejected pooled operands, even though both types
and their pool 706 were inherited. A second equality helper for
type 14202 had the same issue.

The new key permits a pooled struct or enum operand when its type
and pool IDs are inside the common prefix. It retains the structural
type fields and includes the inherited operand ID. The normal
exclusive-span matcher pairs both helpers and their owned allocations.

| Projection | Extra nodes | First append shape mismatch |
|---|---:|---:|
| Previous capture projection | 269 | 1,548,159 |
| Inherited pooled operation keys | 232 | 1,596,425 |

Shape compares node kind, token and flags. The matching shape prefix
does not establish byte equality of the complete node table.
[Original operation](original-operation.json) ·
[Matched trace](operation-pooled.log.gz)

With pooled keys enabled, the existing `initOpen` and `complete`
joins still match their 39 and 37 audited tables, ordered roots and
specialization order. The full actual-install matrix reproduces
checked IR, direct Wasm64 and four warnings at 1, 4 and 8 jobs.
The earlier 548343 launch also passes both ordered audits.
[Existing install matrix](control-proof.json.gz) ·
[Earlier audit](control-548343.log.gz)

## Pair the rest of the matched closure

The first shape difference after the operator fix belongs to the
body of worker node 1379258. Its function ID already maps to ordered
node 1491297. Both have the same source token and mapped result type.
The existing structural capture check had paired nine nodes owned by
that body. The body still had no stable ownership key, so its remaining
allocations were appended again.

The diagnostic matcher reuses the known closure identity after
matching its capture tree. For each of its two completed events, it
checks that the ordered and worker exclusive lengths agree before
passing them to the normal nonconflicting span matcher. The body
owns 241 nodes and nine types on each side. Its preparation owns
another two types. The matcher also pairs the already ordered scope,
symbol, effect, and other associated spans where the lengths agree.
[Closure trace](closure-summary.json) · [Span audit](capture-spans.log.gz)

The node count now matches **1,607,143** on both sides. The previous
conservative byte audit stops at node 363855, where the symbol
references differ by four IDs. The matching count alone leaves the
result unsuitable for installation.

## Reuse the four declarations already present in the coordinator

A comparison of all node fields found 9,009 differences, all in
symbol references. The symbol table carried four extra declarations
beginning at slot 111394. Their declaration nodes had already mapped
to existing coordinator nodes. The original declaration matcher
looked through the launch-prefix node patches, which left these
post-launch declarations outside its search.

The new pass starts from a worker symbol and follows its already
mapped declaration node. It checks the symbol and declaration token,
type, flags, slot, and lexical scope before reusing the ordered
symbol. All four sampled declarations match. The node and symbol
tables then both compare **byte for byte** at 1,607,143 and 113,751
rows respectively. The checker-table audit compares 30 tables exactly
and reports seven mismatches, followed by a separate root-list
mismatch.
[Before symbol repair](differences.log.gz) · [After repair](declarations.log.gz)

## Trace the remaining dependency input

The dependency dump compares ordered and projected lists using the
now-identical node and symbol IDs. All eight differing effect lists
lack the same kind-2 effect for root symbol 3116. The sampled
expression-root and return-root differences also lack that root.
The symbol-root index at slot 3321 retains its input list of 57
entries. The ordered check extends it to 96. This identifies a
shared root input to trace before changing the effect or return
recording logic.
[Compared dependency lists](dependency-lists.json.gz) ·
[Dump run](dependencies.json.gz)

The immediate work is to trace where ordered checking introduces root
3116 before the worker needs it, then measure which differences a
root-input receipt closes. The remaining variable, environment and
syntax tables need their own exact comparisons. The longer path is to
publish completed bodies with stable declaration and scope identities,
including the root inputs they observed. That would move repeated
allocation matching out of the join. The earlier server trace assigns
about 19 ms of ordered work to `prepare`. The amount an actual install
can save remains unknown.
[Server trace](../worker-overlap/archive-replay.json) ·
[Root-order follow-up](../prepare-roots/README.md)

## Reproduce

Start with the capture-alias compiler and reuse runner from the
[overlap experiment](../worker-overlap/README.md#reproduce).
The input C SHA-256 is
`0b7a360211a04e7095c4989a12b8732361610ade500a189ec6f5ef0906a910b9`.
All variants use Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the frozen inputs and [check script](../launch-mirror/check.sh).
Supply these options and disable core dumps for diagnostic runs.

```text
--launch 9854 --index-bounds --early-ownership --stream-call 1035240
--stream-callee 1028544 --extra-alias --structural-keys --only audit-second
--prepare-origins --plain-output
```

- Apply `origins.py` and `operation-keys.py` to the C, then
  `origins-run.py` and `operation-run.py` to the runner. Compare the
  same executable with `--pooled-operation-keys` off and on.
  `inspect-origins.py` extracts the original operation comparison.
- Apply `closure.py` and `closure-run.py` for the targeted
  `--prepare-function 1379258` trace. Pass that trace and function
  number to `inspect-closure.py`.
- Apply `capture-spans.py` and `capture-spans-run.py` for
  `--capture-owner-spans`. Then apply `differences.py` and
  `differences-run.py` for `--prepare-differences`. These audits stop
  on failure. The detailed comparison reports the entire node
  difference count and continues into the other checker tables
  before returning a rejection.
- Apply `declarations.py` and `declarations-run.py` for
  `--mapped-declarations`. Use `--dump-dependencies DIR` and run the
  [dependency comparator](../../../2026-11-30/parallel-typechecking/independent-checkpoints/dependencies.py)
  on the three resulting files.
- To verify the original two checkpoints use the pooled-key
  executable and `--index-bounds --early-ownership
  --pooled-operation-keys --mirror-guards --mirror-pages
  --dual-hybrid-plan PLAN --rounds 0 --plain-output`.
  Use the 548343 plan and `--only trial` for the earlier cut.
