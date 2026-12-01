# Shrink the inherited node image for parallel Blot2 checking

The worker accesses 3,094 of the 16,446 complete node pages present
at launch. The coordinator writes 3,613 of those inherited pages by
the enclosing checker return. Only 969 of its written pages are
outside the worker's access set, which bounds the direct benefit of
omitting unused pages. The prototype also tries giving the worker
its own copy of the 3,094 pages it needs.
[Access profile](plan.json) · [Guarded copy proof](copy-smoke.json).

## Measure the shared pages

The [previous idle-fork control](../check-engine-launch-cost/README.md)
attributed 3,613 copy-on-write page transitions to the parsed node
array. The new trace applies read protection to the coordinator's
inherited nodes and no-access protection to the worker's. Each
lane opens pages on first access. The coordinator records its first
writes and the worker records both reads and writes. The final
partial page remains accessible for existing rows and appends.
The access run checks both lanes through `validateMemberRequirements`
with ordinary checking at demand. It produces the same Wasm and
warnings as the serial reference.

The 8-job Wasm trace sees 2,238 coordinator write pages at ordered
entry and 3,613 at return. The 969 writable pages absent from the
worker trace are already written by entry. The 13,352 omitted pages
form 142 ranges. The guard blocks reads and writes to any page
outside the selected worker image. Omitting every page forces
worker retirement on page 61 before it publishes a result. Both
fault-injection runs complete through the ordinary checker with
exact Wasm, warnings, and specialization order.
[Frozen access trace](train-wasm-8.log.gz) · [Fallback proof](guard.json).

## Keep a smaller worker image

The candidates share the established seven-body installer. The
first forks normally and replaces the unused child ranges with
inaccessible mappings. The second uses `MADV_DONTFORK` on those
ranges and restores the coordinator's fork advice immediately
after launch. The child reserves inaccessible mappings over the
omissions before doing any checker work. Both leave the pages
common to the two lanes shared until a write.

The third copies the 3,094 kept pages into a private sparse
mapping in the child, then moves that mapping over the original
inherited node range. It preserves the original addresses and
protects the same omitted pages. This lets the coordinator regain
sole ownership of the original pages, including pages both lanes
write. The copy stages 12.09 MiB and takes 2.90 ms in its first
matched smoke. That run installs five ready bodies and matches
Wasm64, warnings, and the audit of specializations, bindings,
and per-declaration specialization heads. The two late results
fall back to ordinary checking.

## Matched Blot2 runs

Nine rounds rotate six arms in one Clang 23.1.5 `-O2` executable.
Each fresh process emits direct Wasm64 at `-O0 --jobs 8` on CPUs
0–7 of the Ryzen 7 7800X3D. The inputs and output hashes are those
of the [previous experiment](../check-engine-worker-install/inputs.json).
There is no compiler cache or Wasm runtime. All 54 rows match
emitted Wasm and warnings. Host pressure varies widely in the
series, including in the ordinary arms.

The table compares the smaller images with the same seven-body
installer using an unchanged fork image. The time windows end
when the coordinator returns from the enclosing checker call.

| Worker image | Ready installs out of 63 | Paired coordinator system CPU change | Paired worker setup change |
| --- | ---: | ---: | ---: |
| Full fork | 47 | | |
| Detach unused pages after fork | 49 | −0.07 ms | +1.08 ms |
| Omit unused pages at fork | 52 | −5.03 ms | +1.27 ms |
| Copy kept pages and release inherited nodes | 39 | −2.54 ms | +4.19 ms |

The private copy's system CPU interval spans −12.81 to −0.45 ms.
Its median kernel clock saving is smaller than the additional
worker setup time. It misses more ordered demands in this series.
The paired cold comparison with the ordinary compiler spans both
directions for all three smaller images. The unconditional fork
remains the experimental reference.
[Matched measurements](phases.json) · [Paired analysis](summary.json).

## Verify the page ownership change

A separate idle-child run samples Linux page flags at launch,
ordered demand, and return. The child uses the same mapping
setup and blocks in a pipe without running the checker. The
ordinary outputs and specialization audit match in all six rows.

| Idle child image | Exclusive coordinator node pages immediately after fork | At ordered demand | At ordered return |
| --- | ---: | ---: | ---: |
| Full | 0 | 2,238 | 3,613 |
| Detach unused pages after fork | 58 | 14,621 | 15,996 |
| Omit unused pages at fork | 13,352 | 14,621 | 15,996 |
| Copy kept pages and release inherited nodes | 0 | 16,446 | 16,446 |

The `MADV_DONTFORK` arm regains 4,729 exclusive pages across the
25 tracked arenas, exactly 969 fewer than the full idle fork.
The worker-owned copy restores exclusive ownership of all
16,446 node pages by ordered demand while the idle process is
still alive. Physical ownership and writable PTEs are separate
states. These counters establish that the node copy releases the
sharing, so the subsequent experiment batches the coordinator's
write-permission restoration after the child signals completion.
[Idle-child runs](ptes.json) · [Per-table page flags](ptes-summary.json).

## Batch the coordinator's write faults

After replacing the child's complete node mapping, the child
publishes a release marker. The coordinator then uses
`MADV_POPULATE_WRITE` on the 3,613 pages it previously wrote.
This operation marks the pages writable in 244 batches while
keeping the ordinary fault path available. The first audit
installs all seven bodies and matches Wasm, warnings, and the
full specialization audit.
[Prefault adoption proof](prefault-smoke.json).

The seven-round cold series matches all 28 outputs and warning
streams. Prefaulting takes 0.24 ms at the median. Against the
private-copy arm it changes coordinator system CPU by −2.49 ms
at the paired median, with a resampled interval of −8.53 to
+2.13 ms. It remains +60.81 ms at the paired cold median against
the ordinary compiler. CPU pressure differs substantially within
the series. These variants leave the repeatable cold speedup
unproven. [Prefault measurements](prefault-cold.json).

The training matrix for IR and Wasm at jobs 1, 4 and 8 produces
the same node mask as the initial Wasm run. All 18 output
comparisons match the reference and the specialization audit
matches between the observer and candidate in every pair.
The candidate encounters zero unplanned node accesses. It
installs the available results and falls back on late ones,
including every selected result in one IR and one Wasm row.
[Training comparison](plan-matrix.json) · [One-job Wasm proof](proof-wasm-1.json) ·
[Four-job IR proof](proof-ir-4.json) · [Eight-job Wasm proof](proof-wasm-8.json).

The smaller bounded option is to omit unused pages before fork.
The 969 coordinator-only pages and the 1.27 ms setup increase
limit the expected benefit. The larger route is to separate the
parsed nodes from the checked state. Both lanes could then read
one immutable parse image and write their own node results
in separate tables. This removes the forked node writer
conflict at its source. It
requires a checked-node lookup and an ordered specialization
and effect merge across body boundaries.

## Reproduce

Generate `head-control.c` and `measure-control.py` from the
[launch cost report](../check-engine-launch-cost/README.md#reproduce).
Set `$parent` to that report directory, `$probe` to this report
and `$tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/head-control.c" "$tmp/node-trial.c"
python3 "$probe/copy-pages.py" "$tmp/node-trial.c" "$tmp/node-copy.c"
python3 "$probe/idle.py" "$tmp/node-copy.c" "$tmp/node-idle.c"
python3 "$parent/inventory.py" "$tmp/node-idle.c" "$tmp/node-inventory.c"
python3 "$probe/prefault.py" "$tmp/node-inventory.c" "$tmp/node-prefault.c"
for stage in node-trial node-copy node-inventory node-prefault; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure.py" "$tmp/measure-control.py" "$probe/runner.patch"
patch -s -o "$tmp/measure-copy.py" "$tmp/measure.py" "$probe/copy-runner.patch"
patch -s -o "$tmp/measure-idle.py" "$tmp/measure-copy.py" "$probe/idle-runner.patch"
patch -s -o "$tmp/measure-prefault.py" "$tmp/measure-idle.py" "$probe/prefault-runner.patch"
python3 "$probe/plan.py" "$tmp/keep.bin" "$tmp/plan.json" \
  "$probe/train-wasm-8.log.gz" --writes "$tmp/write-pages.bin"
```

The generated C hash prefixes are `d1d17d4b4cfe`, `1e7974a69651`,
`33a1bbdba8f4` and `d7fab341bdef`. The keep-plan hash starts with
`a0be0927379d`. Pass the same compiler input, frozen stdlib, and
seven relocation plans to the runner under `taskset -c 0-7`, with
`--transfer-group --effect-prelude 265628` as before.

- To profile use `--cut 177 --node-track` with the trial compiler.
  The plan tool accepts one or more traces and keeps the union of
  observed worker accesses.
- To time use the copy compiler and `--cut o177 --cut a177
  --cut d177 --cut v177 --cut z177 --node-plan "$tmp/keep.bin"
  --annotation --transfer-expanded --phase-stats --observe --rounds 9`.
- To reproduce the missing-page test, overwrite a scratch plan of
  the same size with zeros and run cuts `d177` and `v177` with
  `--audit-specializations`.
- To check page flags, use the inventory compiler and idle runner
  with `--cut o177 --cut h177 --cut j177 --cut k177 --cut l177
  --observe --page-inventory --audit-specializations` and the keep
  plan. Feed the compressed log to the previous report's
  `analyze-pages.py`.
- For the output matrix omit `--transfer-expanded` and use
  `--cut o177 --cut z177 --annotation --audit-specializations`
  with `--node-plan` and the matching IR or Wasm relocation files.
- For write prefaulting, add `--prefault-pages "$tmp/write-pages.bin"`
  with the prefault executable and runner. Cut `b177` applies it.
  The timing series rotates `o177`, `z177`, and `b177` for seven
  rounds. Use the same `--observe` and `--phase-stats` flags.
