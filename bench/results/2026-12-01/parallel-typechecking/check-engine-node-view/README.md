# Separate parsed nodes from checked writes in Blot2

The coordinator can check Blot2 and install seven worker results
while the inherited parse pages stay read-only. The narrower
prototype saved **4.63 ms of coordinator system CPU** against
ordinary fork and installed **42 of 49** available worker results
across seven rounds. Its checker window took **7.55 ms longer**
including the final page merge. The paired cold builds still span
both gains and losses. [Matched runs](paired.json) · [Paired analysis](summary.json).

## Keep parsed addresses stable during checking

The [previous page experiment](../check-engine-node-pages/README.md)
found that the worker and coordinator access many of the same
inherited nodes. Giving the worker a private node image moved the
copy cost to worker setup. The new prototype leaves the worker's
launch image alone and protects the coordinator's complete inherited
node pages. The coordinator reads the parsed image and puts its
writes in a separate anonymous mapping. The final partial page and
appended rows use the ordinary representation.

The first version resolves checked storage from the original node
address at every generated dereference. The installer uses the same
view for precondition checks and patches that span page boundaries.
After reaping the worker, the coordinator moves the materialized
page runs back to their original addresses before later phases run.
The write-first arm installs all seven results in the first audited
run, copies 3,572 pages and moves them in 231 ranges in 2.26 ms.
Wasm, warnings, and the specialization audit match the serial
observer. The generated runtime checks more access paths even
when the view is inactive, increasing the executable to 29 MiB.
[First checked-view runs](smoke.json).

## Resolve references to node fields

Routing only whole-node accesses through the view misses references
to individual fields. With that restriction both active arms reach
the 30-second limit. GDB stops the serial arm in `diag_suggest_name`
walking parent scopes. A generic read trace observes `g_load_5`
reading an updated i64 at offset 8 of inherited node 179. The
instrumented `-O0` compiler reaches the end of the checker window
with generic load translation restored, then hits the generated
native call-stack limit. Restoring generic stores without resolving
field references hits the protection guard during checking.
[Typed-only run](typed-smoke.json) · [Generic load trace](generic-trace.log.gz) ·
[Store control](fast-smoke.json).

The element-access variant materializes the page when a generated
array or slice access takes a reference to a 64-byte node. Field
references within the window then point into checked storage, and
the generic scalar loads and stores remain ordinary. The binary
is 9.1 MiB. Its first parallel check installs all seven results and
matches Wasm, warnings, and the specialization audit. Those field
references use the checked mapping's address. The result is a proof
for the captured window, where checked pages merge before later
phases. A general implementation needs a lifetime and identity
contract for references that can persist across that boundary.
[Indexed element proof](elements-smoke.json).

A second narrow variant routes loads and stores for the whole node
and its two scalar field types through the view. References retain
their original numeric addresses. The first run with this layout
installs all seven results and matches the serial audits, at 3,572
pages materialized instead of the 4,361 in the indexed smoke. The
executable is 11 MiB. [Field-width proof](fields-smoke.json).

## Matched Blot2 results

Seven rounds rotate five arms of the same Clang 23.1.5 `-O2`
executable on CPUs 0–7 of the Ryzen 7 7800X3D. Each fresh process
emits direct Wasm64 at `-O0 --jobs 8` on the same
[frozen inputs](../check-engine-worker-install/inputs.json). The
series uses no compiler cache and runs no Wasm workload. All 35
builds match emitted Wasm and the four ordinary warnings. Every
instrumented arm matches the specialization, binding, and head audit.

| Parallel checked view compared with | Coordinator system CPU change | Coordinator user CPU change | Checker window change through page merge | Cold wall change |
| --- | ---: | ---: | ---: | ---: |
| Same seven-body installer, ordinary fork | −4.63 ms | +9.81 ms | +7.55 ms | −57.05 ms |
| Serial checked view | +8.55 ms | −13.54 ms | −2.95 ms | −14.30 ms |
| Ordinary compiler | | | | +2.33 ms |

Values are medians of differences within rounds. The checked
view merges a median of 4,418 pages across 340 ranges in 3.37 ms.
The system CPU difference against ordinary fork has a resampled
interval of −6.89 to −1.49 ms. The same comparison adds 3.31 to
11.88 ms to the checker window. Against the ordinary compiler, the
cold difference spans −43.52 to +37.41 ms. Pure typechecking adds
22.46 ms at the paired median in this series. The eager materialization
and generated address checks consume the kernel saving in this form.

The field-width executable repeats the same five-arm series. All 35
builds match Wasm and warnings. The field-width view installs 45 of 49
results, compared with 36 for ordinary fork in these rounds. It
materializes a median of 3,572 pages and merges them in 2.23 ms.
It reduces the checker window by 6.78 ms against its serial
checked-view control, with a resampled interval of −10.16 to
−4.59 ms. The same candidate adds 3.68 ms to the checker window
against ordinary fork and 68.13 ms to cold wall time against its
ordinary compiler, with a cold interval of −96.96 to +154.14 ms.
[Matched field-width runs](fields-paired.json).

The indexed and field-width output matrices cover both checked IR
and Wasm64 at 1, 4, and 8 jobs. All 36 processes match the reference
output and diagnostics. Each candidate matches its serial observer's
specialization, binding, and head audit. The indexed version installs
all 24 selected results. The field-width version installs 23 and
checks one late body serially in the eight-job Wasm run.
[Indexed IR](proof-ir-8.json) · [Indexed Wasm](proof-wasm-8.json) ·
[Field-width IR](fields-ir-8.json) · [Field-width Wasm fallback](fields-wasm-8.json).

The seven-body installer without the checked view saves 16.23 ms
of coordinator user CPU and adds 18.16 ms of system CPU against
the serial observer. That measures the amount of serial work the
current batch can replace and the cost the handoff must recover.
A small next experiment can keep the write-first view and specialize
only the active checker entry so its field checks stay off ordinary
paths. It targets the local access overhead and still pays for page
materialization and merging. The larger route is a checker entry
that accepts immutable syntax, declaration and effect inputs and
returns body-owned typed rows. Workers could then share inputs in
one process and the coordinator could publish ordered semantic
changes without copying or translating the entire node image. This
requires a representation change and enough independent bodies to
outgrow the measured savings of these seven installs.

The existing `checkEngineBody` trace identifies 1,225 disjoint
subtrees that create no specializations. They account for 32.61 ms
of a 75.27 ms check at the medians across three runs. An individual
subtree takes only 7.50 µs at the median in the middle run. The 63
subtrees at or above 100 µs account for 17.19 ms in that run. These
measurements bound work worth checking for independence. Some
subtrees still consume mutable effects or types. A worker queue
needs batches and live dependency validation to make that work
available before demand.
[Subtree timings](specialization-free.json) ·
[Original trace](../check-engine-continuation/tree.log.gz).

## Reproduce

Generate `node-copy.c` and `measure-copy.py` using the
[page experiment](../check-engine-node-pages/README.md#reproduce).
Set `$probe` to this report and `$tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/node-copy.c" "$tmp/checked-node-view.c"
python3 "$probe/typed.py" "$tmp/checked-node-view.c" "$tmp/checked-node-typed.c"
python3 "$probe/node-stores.py" "$tmp/checked-node-typed.c" "$tmp/checked-node-fast.c"
python3 "$probe/elements.py" "$tmp/checked-node-fast.c" "$tmp/checked-node-elements.c"
python3 "$probe/fields.py" "$tmp/checked-node-typed.c" "$tmp/checked-node-fields.c"
for stage in view typed fast elements fields; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/checked-node-$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure-view.py" "$tmp/measure-copy.py" "$probe/runner.patch"
```

The generated C hash prefixes are `6087188c017b`, `9a3644ee8e05`,
`066261ef4de4`, `4919cddb1f01`, and `5bd1dfc6ee44`, respectively.
Derive the generic trace from `checked-node-typed.c` with
`untyped-reads.py`, then build it at `-O0`. Its source hash
starts with `f9d1a07df779`.

Pass compiler, frozen entry, frozen stdlib, and report to the runner
under `taskset -c 0-7`, with the same seven relocation plans and
`--transfer-group --effect-prelude 265628` as before.

- Run the broad proof with `--cut o177 --cut e177 --cut f177
  --cut a177 --cut x177 --cut y177 --jobs 8 --observe --annotation
  --transfer-expanded --phase-stats --audit-specializations`.
- Run the indexed and field-width proofs with cuts `o177`, `e177`,
  `a177`, and `x177` and the same options. Add `--rounds 7` for the
  paired series.
- For the generic trace use `--cut e177 --jobs 8 --observe
  --audit-specializations`.
- For the output matrix omit `--transfer-expanded`, use `--cut o177
  --cut x177 --annotation --audit-specializations`, and select the
  matching `--kind`, `--jobs`, and relocation plans.
- Pass both paired JSON files to `analyze.py`. Pass the compressed
  `checkEngineBody` trace to `specialization-free.py` to reproduce
  the subtree counts and times.
