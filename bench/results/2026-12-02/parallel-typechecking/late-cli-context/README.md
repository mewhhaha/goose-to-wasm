# Replay the Blot2 CLI result in the coordinator's context

The shadow replay now matches all **2,356 symbols**, **321 dependency
frames**, and **2,772 dependency edges**. It also reproduces the type
and name indexes, generated token spellings, and the other semantic
lookup tables tested here. The ordinary checker still executes the
CLI body. These comparisons verify the proposed projection against
that result.
[Eight-job shadow report](cli-context-j8-shadow.json) · [Output proof](proof.json).

## Use the coordinator's caller state

The [earlier projection](../late-cli-relocation/README.md) aligned the
allocations produced by the worker and the ordinary check. The worker
entered the CLI specialization with caller node 635,440 and dependency
path 571. The coordinator entered with caller node 9,970 and path 32.
The generic parameter's symbol belongs to the caller that declares it,
and the root dependency frame points to that caller's incoming path.
Taking both values from the coordinator's entry state resolves the
last owner and frame mismatches.

For the other symbol differences, replay the 87 name links in order
against the existing hash buckets, using the relocated scopes and
symbols. Six links belonged to work already accounted for at entry.
All name chains, linked symbol IDs, scope keys and hash buckets match.

The worker's dependency edges include calls under frames that the
coordinator completed earlier. Drop 17 of those edges. Add 18 edges
from the worker's recorded call sites when the callee is already
checked at ordered entry and the worker did not record that edge.
The resulting 2,772 edges match in exact order. This extends the
existing checkpoint installer's edge reconstruction to the later call.
[Caller capture](context.py) · [Replay](replay.py).

## Project the other checker tables

| Data | Ordered rows or keys reproduced |
| --- | ---: |
| Appended types from the preceding projection | 336 |
| Appended scopes and edits to inherited scopes | 5,126 and 204 |
| Appended roots and node extras | 3,642 and 4,179 |
| Appended syntax rows | 8,001 |
| Appended tokens and identifier index insertions | 99 and 2 |
| Type index links and buckets | 38,156 and 131,072 |
| Effect and return-root list updates | 291 and 42 |
| Effect hash keys for the still-active callers | 1,227 |

Two generated `__goose_result` names encode the local node ID. Rebasing
the suffix and interning the new spelling reproduces all 38 appended
text bytes, the two token hashes and the two identifier index writes.
The two diagnostic columns saved by the checked-IR run also match.

The sparse projection reproduces variable lookup, both root indexes,
the syntax lookup including its initialized tail, the reparse token
index, and the nonnegative proof index. It matches the two extra-node
indexes and the two arrays allocated by the detached parser. The
inherited type and variable edits also match.

Appending every worker effect to the entry hash without retiring
completed functions exhausted the table's slots. The ordinary checker
drops completed functions when it rehashes. The prior checkpoint
installer already rebuilds from live functions. The replay verifies
exactly the 1,227 keys still needed by the two active callers. The
ordinary table also retains completed entries. Its raw bucket layout
is outside this comparison.
[Row projection](payload.py) · [Index replay](indexes.py).

## Verify and bound the payoff

Independent one-, four-, and eight-job captures agree on the verified
semantic rows. The one-job checked IR and four- and eight-job direct
Wasm64 outputs match their pinned hashes and warning bytes. All three
builds install the original four checkpoints. The optional CLI path
still uses the ordinary output. The snapshot instrumentation is
excluded from performance measurements.
[One job](cli-context-j1-shadow.json) · [Four jobs](cli-context-j4-shadow.json) ·
[Eight jobs](cli-context-j8-shadow.json).

A staged transfer for the frozen input can now use these replay rules
in native code, with validation before modifying the coordinator.
The audit still leaves scratch worklists, memoization state and
caller cleanup to account for. It also relies on the earlier
shadow alignment of ordered allocations. A live stage needs to plan
or guard that layout at entry using the packet and accepted
predecessor state. The earlier **11.85 ms** serial body cost is the
gross ceiling for this one call. Its median **3.96 ms** worker lead
is the observed time available to package the result before demand.
No new end-to-end speedup has been established.

A broader implementation would give worker rows stable identities
at allocation and defer context-dependent names and needs until
ordered commit. That moves the reconciliation rules into the
checker instead of learning a layout at each call site. It requires
changes to the representation and scheduler. The cold impact of
that design remains unmeasured.

## Reproduce

Generate `late-cli-relocation-maps.c` using the
[allocation trace experiment](../late-cli-relocation/README.md#reproduce).
Keep its frozen inputs, launcher and affinity.

```sh
python3 "$probe/context.py" "$tmp/late-cli-relocation-maps.c" "$tmp/late-cli-context.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/late-cli-context.c" -lm -ldl -o "$tmp/goosew-dispatch-late-cli-context"
```

The generated C hash begins `eed24dc04480` and the executable begins
`316de7e14a36`. Use the earlier allocation trace's single-arm command
with `GOOSE_FIRST_CLI_EXPORT=PREFIX` and this executable. Capture
`ir` at one job and `wasm` at four and eight jobs. Name the reports
`cli-context-jJOBS.json`. Run the following on each capture.

```sh
python3 "$probe/replay.py" "$prefix" --source "$tmp/late-cli-context.c" > "$report_dir/cli-context-j$jobs-shadow.json"
python3 "$probe/verify.py" "$report_dir"
```
