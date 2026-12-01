# Reuse the Blot2 prelude and isolate the fork cost

The coordinator can reuse the worker's `annotation` check as well as
six later bodies. In the first audited run all seven installs match
Wasm64, warnings, and the specialization and binding tables. In seven
matched rounds, adopting `annotation` saves **7.81 ms** at that call
boundary. A separate idle-fork control adds **18.23 ms** of coordinator
system CPU through the enclosing checker return. The cold speedup
remains unproven.
[First adoption](prelude-smoke.json) · [Matched controls](controls.json).

## Use the worker's prelude

The [earlier worker](../check-engine-worker-install/README.md) runs
`annotation` to discover effects in the ordered recursive sequence.
It can finish that call before the coordinator asks for it. The new
plan captures the ordinary call and the worker prelude separately.
The worker has 260 new specializations at that boundary, while the
ordered check creates 139. The install preserves the ordered cursor
and allocation order.

The full worker footprint contains 64,246,012 appended and modified
bytes, including two large tables of mostly empty list heads. The
compact fixture publishes only the 1,679,616 worker bytes used in the
projection. About 1.60 MB of those bytes transfer directly. The plan
still carries 6,608,521 coordinator-specific result bytes. Output
correctness is established for this captured compiler and frozen
workload. An ordinary compiler needs to derive that state from live
checker results and validate dependencies at demand.
[Paired footprints](captures.tar.gz) · [Capture trace](capture.log.gz).

All 42 controls match emitted Wasm and the four ordinary warnings.
The seven candidates without mapped defaults adopt `annotation` in
all seven rounds, with a median 4.86 ms for its guard and installation.
The call saves 7.81 ms against the no-fork observer at the paired
median, with a resampled interval of −9.21 to −6.51 ms. Across the
whole measured window, these candidates save 13.36 ms of coordinator
user CPU and add 19.16 ms of system CPU at the respective paired
medians. The same setup covers each call boundary and charges the
installation to the receiving compiler.

The smaller alternative is to transfer exact matching subtrees inside
`annotation`. In the first two preceding trace rounds, 283 subtrees
have the same unique structural shape. Assuming a 0.1 ms cost to
adopt each result leaves 2.39 and 3.72 ms of modeled savings. Those
estimates advance the deadlines after each selected group. They leave
less room for handoff costs than the captured whole call.
[Nested trace analysis](nested.json).

## Separate the inherited image from worker execution

The no-fork observer marks the existing launch, the call to
`annotation`, and the ordinary `validateMemberRequirements` demand
and return. The idle arm forks at the same launch and leaves the child
blocked in a pipe read through the ordered return. It uses no worker
checker or installer. Both controls produce the same specialization
and binding audit as the candidate in the first audited runs.

The idle arm adds 18.23 ms of coordinator system CPU at the paired
median, with a resampled interval of +15.12 to +23.96 ms. The raw
minor-fault medians move from 6,213 to 14,827. This controls for
competing checker execution and includes fork setup, mapping
ownership, and the ensuing copy-on-write faults. The frequent faults
are consistent with the system cost of sharing writable inherited
arrays. These counters do not identify the individual tables.
[Markers and timings](controls.json).

## Map empty list heads

The worker can map a file containing the dense default list head
instead of writing a default into every slot. Changes still write to
private pages. The prototype maps 40.36 MiB for its effects and
return-root heads in three extents. It falls back to the existing
fill for small and unaligned ranges. The byte layout and row IDs
are the same in the native checker and the existing guards.

In the seven-round candidate this changes worker system CPU by
−0.69 ms at the paired median, with a resampled interval of −9.12
to +7.63 ms. Host contention varies substantially in this series.
The effect-head mapping by itself leaves a repeatable saving
unproven. [Worker comparison](controls.json).

The supplementary matrix installs `annotation` at 1, 4 and 8 jobs
in both checked IR and Wasm. Each run matches the two output forms,
diagnostics and the ordered specializations. Five candidates adopt
all four requested results. The four-job IR candidate accepts two
and falls back for the other two when their packets arrive late.
[One-job IR](proof-ir-1.json) · [Four-job IR](proof-ir-4.json) ·
[Eight-job Wasm](proof-wasm-8.json).

A second screen uses the head mapping in the coordinator too. Its
no-fork control maps 40.18 MiB in five extents. All 35 outputs match.
Against the same coordinator mapping with an serial check,
the two-mapping candidate adds 17.16 ms of system CPU through the
ordered return at the paired median. It adds 24.21 ms of pure
checking and 13.15 ms of cold wall time. The cold interval spans
−18.30 to +87.06 ms. Against the ordinary arm it is 63.11 ms slower
at the paired cold median. This keeps empty-head mapping separate
from the inherited-image cost.
[Coordinator-mapping proof](dual-template-smoke.json) ·
[Matched comparison](dual-template.json).

## Locate the inherited page writes

A separate Linux page inventory follows 25 large arrays while the
idle child holds the launch image. The no-fork control keeps the
same page counts exclusive. With the idle child alive, the parent
regains exclusive mappings on 5,698 initially shared pages by
ordered return. The parsed node array accounts for **3,613 pages**
(14.11 MiB), including 2,238 by ordered demand. It accounts for
63% of the observed transitions. The next three tables are the
node nonnegative facts (525), node extra index (400), and node
root index (280). Both controls match the exact emitted Wasm and
specialization audit. This inventory is separate from the timing
series and covers only initially allocated, complete pages.
[Page counts](pages-summary.json) · [Output proof](pages.json).

The narrow memory experiment is to measure the worker's actual reads
of inherited node pages and detach unneeded ones before the
coordinator writes to them. The 3,613 pages bound the node-specific
opportunity in this control. A guarded trial also needs to account for
mapping and tracking costs. A longer-term implementation can keep
parsed nodes immutable and let both checkers write checked rows and
facts into separate overlays. It would spread the cost over the
result rows, preserve the reader's parse image, and remove this
large source of inherited COW. Result publication still needs an
ordered specialization and effect contract.

## Reproduce

Generate `stop.c` and its runner from the
[worker installation experiment](../check-engine-worker-install/README.md#reproduce).
Set `$probe` to this report and `$tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/stop.c" "$tmp/prelude-transfer.c"
python3 "$probe/head-template.py" "$tmp/prelude-transfer.c" "$tmp/templated.c"
python3 "$probe/head-control.py" "$tmp/templated.c" "$tmp/head-control.c"
for stage in prelude-transfer templated head-control; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure.py" "$tmp/measure-stop.py" "$probe/runner.patch"
patch -s -o "$tmp/measure-control.py" "$tmp/measure.py" "$probe/control-runner.patch"
python3 -c 'from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes((b"\xff"*16+b"\0"*4)*1750000)' "$tmp/heads.20"
```

The generated C hash prefixes are `d0f8333ca934`, `fea3533853af`
and `3ee10eaa7623`. The list-head template hash begins `32fd0139a59b`.
Generate the existing six plans as before. Use the paired
`rows.265628` files with the preceding `plan.py` to generate the full
plan, then pass that plan and `transfer.265628` to `compact.py`.
The compact Wasm plan for eight jobs has a hash beginning
`9140c78e1551`. To regenerate the IR or one-job plans use the earlier
[mutation capture recipe](../check-engine-effect-frontier/README.md#reproduce)
with body `265628` and the matching `--kind` or `--dump-ir` and
`--jobs` flags. The previous report supplies the other three body
captures for each parser and output mode.

Pass compiler, frozen entry, frozen stdlib and output JSON to the
runner under `taskset -c 0-7`. Use direct Wasm64 and the previous
`--transfer-plan <prefix> --transfer-group --effect-prelude 265628`
options. Compiler cache and Wasm runtime are outside the series.

- Use `--cut o177 --cut h177 --cut q177 --cut a177 --observe
  --annotation --transfer-expanded --audit-specializations
  --phase-stats` for the first audited run.
- For the phase screen use `--cut o177 --cut h177 --cut q177
  --cut a177 --cut t177 --observe --annotation --transfer-expanded
  --phase-stats --rounds 7 --empty-head-file "$tmp/heads.20"`.
- For the coordinator mapping run use the control executable and
  control runner with `--cut o177 --cut m177 --cut t177 --cut u177
  --observe --annotation --transfer-expanded --phase-stats
  --rounds 7 --empty-head-file "$tmp/heads.20"`.
- For the four-body output proof omit `--transfer-expanded`, use
  `--cut o177 --cut t177 --annotation --audit-specializations
  --empty-head-file "$tmp/heads.20"`, and vary `--kind` and `--jobs`.
- Pass the JSON reports to `analyze.py` for paired summaries. Use
  `nested.py` with the previous `readiness.py` and the
  [seeded trace](../check-engine-effect-frontier/seeded-timing.log.gz)
  for the lookahead estimate.

For the page inventory, apply `inventory.py` to `head-control.c`
and build it with the same flags. Its C hash starts with
`c866c1d38d44`. Apply `inventory-runner.patch` to the control runner.
Use `--cut o177 --cut h177 --observe --page-inventory
--audit-specializations`. Pass the generated C and compressed log
to `analyze-pages.py`.
