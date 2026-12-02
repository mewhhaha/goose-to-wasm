# Install the live Blot2 CLI specialization at ordered demand

The coordinator can return the worker's specialization symbol and
skip the ordinary `process<S>` body. The displaced ordered region
contains 321 body-check frames, adds 83 specializations, and emits
four warnings. The experimental install consumes rows produced by the
live worker. The layout records row coordinates and reference kinds
from the frozen captures. This mode is specific to the pinned Blot2
input and its compiler configuration.
[Layout generator](layout.py) · [Worker packet and stage](core.c) ·
[Installation](install.c).

## Reconstruct the ordered state

The worker sends a 2.32 MB payload for 19 checker tables alongside
the existing raw node packet. The coordinator rebases the IDs before
writing to its live state. The detached parser's 951,434-entry index
has five occupied entries. The packet sends those five and initializes
the rest on install. The appended diagnostic messages and warning rows
travel with the packet.

The ordered name and specialization indexes are reconstructed from the
coordinator's entry chains and the worker's relocated rows. The worker
also records 3,121 call sites. Reconciling those with the coordinator's
already checked callees produces 2,772 dependency edges in order. The
stage audit checks 44,789 appended rows from the worker and 951,429
empty parser index entries, 231 inherited edits, the name and
specialization index writes, and the 51,135 node rows. All
match ordinary checking at one, four, and eight jobs.
[Staging proof](summary.json).

A successful install also reconstructs the six reference indexes,
type and extra lookup tables, effect and return lists, and the
identifier index. It keeps the caller's live worklist prefixes and
invalidates memoized cursors. The prior [scratch experiment](../late-cli-early-start/README.md#leave-temporary-lists-with-the-worker)
verified that the discarded suffixes leave compiler output unchanged.
The entry guard checks the writer binding, inherited rows and table
sizes, and SHA-256 digests of all sources in order. A matching frozen
configuration enables this path. A late or rejected packet leaves the
ordinary call in control. The SHA pass can run in the existing
independent checker worker before the relatively late CLI deadline.
[Index layout](index-layout.py) · [Install generator](install.py).

## Correctness

The adoption tests require the install marker and confirm that the
coordinator skips the ordinary body. They compare checked IR, Wasm64,
and warning bytes at one, four, and eight jobs. The wrong writer kind
makes the worker decline the call. The coordinator still produces the
pinned Wasm and warnings on that path. These proofs use the frozen
Blot2 and stdlib inputs and the preceding four ordered checkpoints.
[Proofs and fallback](summary.json).

Three earlier trials identified distinct fallback paths. Enabling the
call recorder without the fast frame hook caused the speculative child
to exit, leaving ordinary checking in control. Starting the source
hash only in the first checkpoint launcher left its result absent in
the selected pair schedule. One four-job attempt on the corrected
launcher produced a different worker prefix and rejected the packet.
The ordinary call reproduced the pinned outputs in all three trials.
[Call-hook rejection](cli-core-hook-rejection-8.log.gz) ·
[Unused hash launch site](cli-install-hash-site-miss.log.gz) ·
[Four-job layout rejection](cli-install-layout-reject-4.log.gz).

## Timing

Each series rotates four configurations for nine rounds at eight jobs
with direct Wasm64 `-O0`, Clang 23.1.5 `-O2`, and CPUs 0–7 of the
Ryzen 7 7800X3D. Each build starts a fresh compiler process with no
compiler cache or Wasm runtime. All 72 timed builds reproduce the
pinned Wasm and warning bytes. The two series use separate executables
and compare the same executable within each round.

| Paired change with CLI install | Series A | Series B |
| --- | ---: | ---: |
| Pure checking vs full staging and ordinary CLI body | −13.03 ms | −0.41 ms |
| Wall time vs four checkpoints | +14.38 ms | −0.40 ms |
| Wall time vs ordinary checking | +61.26 ms | +73.20 ms |
| Installed the CLI result | 9/9 | 8/9 |

The local commit takes **2.61 ms** and **2.57 ms** at the two medians.
The ordinary CLI body takes **11.74 ms** and **12.24 ms** in the
stage-only arms. Receiver staging still takes about **4 ms**. In the
final series one attempt rejects a different worker prefix and falls
back. Cold builds remain slower than ordinary checking. The final
series has high wall-time variance, with the candidate ranging from
125 ms faster to 221 ms slower than the ordinary arm.
[Series A](cli-install-cold-a.json) · [Final series](cli-install-cold-b.json).

An earlier repeat emitted the pinned Wasm and four warnings, but a
numeric tail from a split peer trace record also reached the diagnostic
comparison. This series is excluded. The final build emits short peer
trace records in one write and adds guards for full list staging and
reuse of a consumed packet. Series A uses the prior executable with
hash prefix `daba582aa27e`.
[Excluded comparison](cli-install-trace-reject.json) · [Trace](cli-install-trace-reject.log.gz).

The last earlier checkpoint join takes about **50 ms** at both medians,
including waiting for its packet and applying it. Reducing the waiting
and copying at that join is the immediate performance opportunity.
The duration is an upper bound on the possible saving from that join.
Removing the entire CLI install would have a smaller effect on this
remaining gap. For a broader design, use reusable worker state and
body-local allocation with stable identities so results can be
published without copying and reconciling whole compiler snapshots.
That requires changes to allocation, the dependency scheduler, and
ordered specialization publication. The cold gain is unmeasured.

## Reproduce

Generate `late-cli-early-start.c` and `measure-late-cli-early-start.py`
from the [early-start experiment](../late-cli-early-start/README.md#reproduce).
Generate the `cli-context-j8` capture from the
[caller-state experiment](../late-cli-context/README.md#reproduce).
Set `probe` to this directory and `tmp` to the artifact directory.

```sh
python3 "$probe/layout.py" "$tmp/cli-context-j8" "$tmp/late-cli-core-layout.h"
python3 "$probe/index-layout.py" "$tmp/cli-context-j8" "$tmp/late-cli-install-layout.h"
python3 "$probe/build.py" "$tmp/late-cli-early-start.c" "$tmp/late-cli-core.c"
python3 "$probe/install.py" "$tmp/late-cli-core.c" "$tmp/late-cli-install.c"
python3 "$probe/runner.py" "$tmp/measure-late-cli-early-start.py" "$tmp/measure-late-cli-core.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/late-cli-install.c" -lm -ldl -o "$tmp/goosew-dispatch-late-cli-install"
```

The final source and executable hashes begin `d9af65470d39` and
`8f13320981935`. The core and index layout headers begin
`157d2e65f838` and `344824e7b730`.

Use the frozen early-start launcher and binding seed. For staging
proofs, select the single installed arm with `GOOSE_FIRST_CLI_CORE=1`
and `GOOSE_FIRST_CLI_INSTALL=stage`. Enable the node audit and bounded
wait for these proofs. For adoption proofs, use `GOOSE_FIRST_CLI_INSTALL=commit`.
Repeat both Wasm and checked IR at the indicated job counts. The
fallback uses writer kind `9` instead of `8` in the binding seed.

The comparison runner uses the early-start timing flags with
`--compare-late-cli-transfer --stable-transfer-layout --no-proof` and
no test-only wait. It rotates ordinary checking, four checkpoints,
full staging followed by the serial CLI body, and actual install.
Use `verify.py` on the folder containing the reports and traces.
