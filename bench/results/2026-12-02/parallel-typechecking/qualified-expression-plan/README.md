# Prepare qualified Blot2 names in parallel

The checker can consume worker-prepared qualified names in the middle
of ordinary function checks, including during specialization. On the
frozen direct Wasm64 build, the compact index supplied 38,366 matching
lookups from 8,446 entries. The worker tasks share the prepared
declaration tables for this stage. They produce name selections, and
the ordered checker still checks arguments, selects overloads, creates
specializations, and emits diagnostics.

## Find an independent part of the call

The previous [member batch](../member-sibling-batch/README.md) needed
the active checker state to match the ordered specialization sequence.
For a two-part `namespace::member`, the declaration that qualifies a
call or type name can be resolved before those specializations exist.
Workers can build it without forking or using the body's private
state. The ordered checker can reject the result if its lexical
namespace or the namespace member declarations have changed.

The first probe scans source tokens in parallel, resolving the last
part of each qualified name for value, function, and type use. The
ordered checker resolves the namespace and verifies it at adoption.
It consumed 38,365 of these lookups on each of the six output checks.
Preparation visited 1,760,939 tokens and materialized 48,199 entries.
The eight-job audits measured 4.34–5.16 ms to prepare the plan.
[Token output proof](token-proof.json).

The compact probe builds the three selections once per name in
each prepared namespace. Worker ranges visit the initial symbols
and insert distinct keys into a read-only index. A pool barrier
publishes all rows. Each result carries the count of declarations in
its namespace. The coordinator guards the caller's lexical scope
against nested namespaces and uses the existing resolver when a
namespace could shadow the prepared root. The final eight-job
audits measured 1.48–1.66 ms of preparation.

The first compact guard rejected a result whenever the root's
declaration count changed. It supplied only five lookups. A second
variant narrowed the local shadowing guard and still supplied five.
The final variant invalidates root lookup on a new root namespace.
New functions or values in the root do not hide an existing
namespace. A namespace's own declaration count still guards its
member selections. In the first smoke, 38,361 of the 38,366 adopted
lookups already had a different root declaration count. The audit
reruns the original head and member lookup for each adoption.
[Original compact proof](first-compact-proof.json) ·
[Caller-scope proof with the old root guard](scope-only-proof.json) ·
[Final smoke](final-smoke.log).

## Verify the result

The output matrix checks direct Wasm64, checked IR, and warnings at
1, 4 and 8 jobs. Each matrix includes ordinary, worker-plan, and
worker-plan audit runs. The final generator records the order of the
ordinary specializer's allocation events, including the original
declaration, selected symbol, binding range and binding hash. It
records 3,528 events with the same digest, `8ab728c1706b0510`, across
the final matrix.
[Output and specialization proof](final-proof.json).

A second fixture exercises a function and namespace sharing a name,
a local value shadowing that name, a qualified type, a qualified
global, overloaded calls, and a missing member. The resolved and
missing variants retain their ordinary output and diagnostics in
both audit modes.
[Fixture generator](witness.py) · [Results](final-witness.json).

## Cold builds

The timing series compare option settings within the same executable.
All runs compile the frozen inputs to direct Wasm64 `-O0 --jobs 8`
without a compiler cache or Wasm execution. Samples rotate the
ordinary, duplicate ordinary, parallel-plan and serial-plan arms on
CPUs 0–7 of the Ryzen 7 7800X3D. Type-check time excludes lifetimes.

The token pass changed checking by +12.44 ms at the paired median
and cold wall time by +26.10 ms in five rounds. The duplicate
ordinary arm changed by −6.03 ms in checking and −265.92 ms in
wall time. Concurrent builds created substantial variation.
[Token timings](token-phase.json).

The compact pass also produced no measured cold speedup. The median
ordinary cold build was 1,913.39 ms.

| Arm over nine rounds | Paired type-check change | Paired cold change | Resampled cold interval |
| --- | ---: | ---: | ---: |
| Compact plan, parallel | +7.21 ms | +43.23 ms | −15.65 to +111.57 ms |
| Compact plan, serial | +0.45 ms | +63.57 ms | +33.78 to +117.47 ms |
| Duplicate ordinary | −0.13 ms | +60.16 ms | +8.49 to +119.82 ms |

The duplicate ordinary variation limits the cold inference.
The compact index handles the observed names correctly. Its
preparation and validation showed no net reduction in type-check
time. The implementation remains a benchmark probe.
[Compact timings](final-phase.json).

## What this establishes

The compact namespace index is a small way to move lookup work
outside the ordered checker without copying process state. Its
measured scope is 38,366 uses and its timing result gives no basis
for enabling it on cold builds. One incremental test is to time
the removed lookup and its guards in the same execution. That
would distinguish the replacement cost from scheduler variation
before spending more on this disjoint stage.

A larger partition would prepare a span of expressions per
function from published local types, with unresolved calls and
effects as explicit inputs to be completed by the coordinator.
One result per span would amortize the validation across many
operations and permit work across earlier sibling boundaries.
This needs a portable representation for local bindings and
requirements whose canonical specialization IDs are assigned at
ordered demand. The previous member study puts the ordinary work
in three representative sibling bodies at about 11 ms. The
amount a span worker can remove is still unmeasured.

## Reproduce

Use compiler source commit `d262734` and the frozen input and
standard library from the [member batch](../member-sibling-batch/README.md).
Set `study` to this directory and `tmp` to scratch storage. The
original native C emitter has SHA-256
`1279a1d117eb3d4b9d804a0664df06ad3632e0127a5aaa3e1fe3eaeb171e4354`.
The generated C patch uses the pinned model layout and local variable
positions from that emitter.

```sh
"$emitter" selfhost/main.goose --stdlib stdlib --target native -O2 --jobs 1 \
    -o "$tmp/base.c" --wasm-stats "$tmp/compiler-names.json"
python3 "$study/build.py" "$tmp/base.c" "$tmp/compiler-names.json" "$tmp/plan.c" --trace-specializations
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/plan.c" -lm -ldl -o "$tmp/goosew-plan"
taskset -c 0-7 python3 "$study/measure.py" "$tmp/goosew-plan" "$blot" "$blot_stdlib" \
    "$tmp/phase.json" --rounds 9 --compact
taskset -c 0-7 python3 "$study/measure.py" "$tmp/goosew-plan" "$blot" "$blot_stdlib" \
    "$tmp/proof.json" --proof --compact
taskset -c 0-7 python3 "$study/witness.py" "$tmp/goosew-plan" "$blot_stdlib" "$tmp/witness.json"
```

For the first token probe use `--token-only` instead of
`--trace-specializations` on the generator. Omit `--compact` from its
timing and proof invocations. The base C hash is
`2b4986048b92582487b43798181316e4a21b7324c4a5a4126136004646805f5f`.
The final C hash is
`e4396fd1ecd26d8963afcde0c5ceb1938d7f610daebfebe7c09b1bd40279a70f`.
The final executable hash is
`e7a079a91c3697dd32320aed20c6d31dd51e561ea893d256eb456c9fd0cbef38`.
The compiler was built with Clang 23.1.5.
