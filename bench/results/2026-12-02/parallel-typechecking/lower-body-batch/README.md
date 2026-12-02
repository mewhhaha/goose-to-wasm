# Publish four Blot2 lower-body results from one retained worker

One worker checks `allBindings`, `allBodies`, `finish`, and `check`
inside the ordinary `lower` subtree. The coordinator can install all
four results and skip **537 serial body-check entries**. Six proof
configurations exercise these installations and match ordinary checked
IR or direct Wasm64, warnings, and the specialization tables at one,
four, and eight jobs. The timing comparisons show no cold speedup.
This frozen-input experiment uses relocation data from paired captures
of the same benchmark.
[Output matrix](proof.json).

## Find a group with lead time

The [body schedule trace](../body-schedule/README.md) measured `lower`
at 17.83 ms between `check` and `compile`. Four disjoint children of
`lowerOwned` account for most of this cost. The compiler launches one
worker after `collectModuleHeaders` returns, then that worker checks the
whole subtree with the ordinary checker. It retains its private state
from one body to the next.

| Body | Ordered body time | Worker finish ahead of demand |
| --- | ---: | ---: |
| `allBindings` | 1.16 ms | 16.31 ms |
| `allBodies` | 5.47 ms | 10.65 ms |
| `finish` | 3.08 ms | 11.84 ms |
| `check` | 5.44 ms | 7.95 ms |

These are from one trace with frame and specialization logging, before
packing or installing anything. The worker produces the same number
of specialization and body entries for all four. The first three
specialization key sequences match. In `check`, the first raw binding
hash difference is at slot 15, with the same declaration token. The
captured transfer reconciles the different local IDs and verifies the
fixed ordered rows. Calling the four siblings directly from the worker
adds seven body entries before `finish`, so installation uses the
normal enclosing call.
[Launch sweep](smoke.json) · [Early-launch trace](headers.log.gz).

Launching at the earlier `effectHeaders` return gets the whole packet
candidate more than 31 ms ahead of the ordered `lower`, before
packing. The worker creates 29 extra specializations and 54 extra
body entries. The first `allBindings` divergence starts at its first
nested body, before the allocator produces the same declaration token
with a different binding hash at specialization slot 3. The out-of-order
callee state must be reconciled before using those results.
[Earlier cut](final-smoke.json) · [Earlier keys](effects.log.gz).

## Install at ordered demand

Each packet carries live worker rows. The coordinator checks the
expected entry lengths, scalar state, and changed row preimages before
applying the captured relocation and the ordered result. The worker
keeps running after each publication. Large packets optionally use
one read-only packing helper, with separate buffer slices and a join
before publication. The packer checks and copies each worker range in
one pass. A late or rejected packet leaves its original body check in
control. The proof mode permits a bounded wait to verify all four
installs even when earlier installs advance demand for the final body.
[Installer generator](install.py) · [Recorder](capture.py) ·
[Eight-job captures](captures-8-wasm.tar.gz) · [Plan hashes](plans.json).

The byte comparison after `mainEntry` includes the internal
specialization records, binding rows, and specialization lookup rows.
All 12 output processes share the same ordered-state digest.
Flipping one byte of the first ordered preimage for `allBindings`
rejects just that packet. The other three bodies still install and
the Wasm, warnings, and ordered specialization rows match.
[Rejection proof](rejection.json) · [Changed byte](rejection-offset.json).

## What the overlap costs

Seven phase rounds and 17 independent cold rounds use the same executable
for every arm in each series. They compile directly to Wasm64 `-O0`
without a compiler cache or wtime. All 120 outputs and warnings match.
The observer records the ordinary bodies without launching a worker.
The worker-only arm computes the bodies without publishing packets.

| Arm | Cold wall median | Paired cold change vs ordinary | Paired pure check change vs ordinary |
| --- | ---: | ---: | ---: |
| Ordinary | 1,821.80 ms | | |
| Observer | 1,824.80 ms | −44.21 ms | −6.19 ms |
| Worker only | 1,942.67 ms | +57.79 ms | +16.65 ms |
| Install ready packets | 2,065.02 ms | +85.16 ms | +14.90 ms |
| Install with at most 3 ms of waiting per demand | 2,087.45 ms | +281.71 ms | +13.31 ms |

Cold elapsed time varies with host load. The ready-only cold interval is
−32.72 to +421.59 ms, with 5 wins in 17 pairs. The bounded-wait interval is
+23.85 to +446.69 ms. In the separate phase screen, the ready-only arm
shortens the coordinator's `lower` window from 15.87 to 13.10 ms compared
with the observer at the arm medians. Its full pure-check change against
ordinary is slower by 4.47 to 16.98 ms in the resampled interval. The
worker-only cost already exceeds the local saving. The first
three-packet executable also installs all three in all nine rounds and
loses all nine cold comparisons against its own ordinary arm.
[Phase series](phase.json) · [Cold series](cold.json) · [Earlier three-packet series](triple-cold.json) · [Paired analysis](summary.json).

The final `check` packet installs in six of seven phase runs when
waiting is allowed, and seven of 17 plain cold runs. Successful phase
installs take 4.70 ms at the median, including the wait. Its eight-job
Wasm plan moves 3.54 MB of live rows and writes 4.74 MB to ordered state.
The specialization lookup tail alone accounts for 1.18 MB, with 73,649
default rows and 14 populated rows. Writing that tail from a sparse
description could reduce data movement at the join. The experiment
measured the footprint and leaves that timing unmeasured.

The larger opportunity remains private body checking with shared
immutable declarations and a compact representation of new type and
specialization keys. The earlier cut has room to check the whole group,
but needs those dependency keys and their effects from the ordered
producer. The later cut demonstrates ordered publication and prices
the cost of carrying complete checker tables. More packing lanes can
shrink individual publications while leaving those costs in the path.
[Earlier scheduling costs](../body-schedule/README.md).

The [whole-subtree follow-up](../lower-predecessors/README.md) locates
the producers of redundant specializations, bypasses 589 body entries
at one ordered boundary, and compares faster publication paths.

## Reproduce

Use the [previous four-body experiment](../post-check-handoff/README.md#reproduce)
to generate its `fresh.c`. Only its ordinary checker runs in this
experiment. Use the same frozen inputs and Clang 23.1.5. Let
`study` refer to this directory, `tmp` to scratch storage, and
`prior` to the December 1 parallel-typechecking directory.
[Generated source and executable hashes](versions.json).

```sh
python3 "$study/build.py" "$tmp/fresh.c" "$tmp/lower.c"
python3 "$study/capture.py" "$tmp/lower.c" "$prior/reverse-writes/write-trace.py" "$tmp/capture.c"
python3 "$study/install.py" "$tmp/capture.c" "$prior/check-engine-worker-install/transfer.c" "$tmp/install.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/install.c" -lm -ldl -o "$tmp/goosew-lower"
```

In `probe.py`, use the compiler, frozen entry, frozen stdlib, and
the [reference hashes](../body-schedule/verification.json). The runner
pins direct Wasm64 `-O0` and checks diagnostics. Use CPUs 0–7 of the
Ryzen 7 7800X3D. Set `GOOSE_LOWER_CAPTURE="$tmp/lower-8-wasm"` and
run the `headers` arm to capture. The archived packet source preserves
the eight-job Wasm pair. Use the existing
[packed plan generator](../member-ordered-install/plan.py) on each
paired prefix `lower-8-wasm.ID` and name the resulting file
`transfer.ID`. The IDs are 539876, 542932, 545113, and 549756.
For other output modes and job counts, use the matching `--ir`
and `--jobs` flags at both capture and compilation.

For comparison pass `--plan` with that directory. Use
`ordinary observe headers install:parallel install:wait`
for the trial arms. Add `--stats` only for the phase comparison.
For exact output and order checks, compare `ordinary install:wait`
with `--state --require 4 --wait-us 20000`. The separate cold
series uses a 3 ms wait limit for the bounded-wait arm.
