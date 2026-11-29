# Reusing ordered reads across discovery passes

The read probe reached the class storage that changed in Blot2’s `substituteNode`. In the changing pass it reused **14 of 16** reads of that storage. One previously seen read failed its guard and one input was new. It reused **all 16** in each of the next two passes. The actual read, write, and alias-effect trace still matched all **4,764** recorded events. [Focused run](read-regions.json) · [Ordered trace](blot2-events.json.gz)

Across cold Blot2 with the load probe enabled for all class bodies, it skipped **551,096 of 729,866** load evaluations. The unpinned runs and the nine-round repeat using one logical CPU per physical core both showed higher CPU time and lifetime-analysis time with the probe enabled. The probe demonstrated ordered reuse under a real dependency change. Per-load reuse still added cost at this granularity. [Paired runs](read-region-samples.json.gz)

## Which operations the experiment skipped

The first variant records read marks for an AST path consisting of an owned name and member, index, or slice operations. A guard checks the cell bindings, root contents and live contents, and alias versions that path used. On a hit it reissues those marks in order and returns the prior lifetime value. The original evaluator still handles construction effects. The variant skipped **12 AST visits** in the sampled frame and **1,299** across Blot2. The sampled path visits did not consume the changed root.

The second variant uses those guards around two read operations, contents plus alias overlay and typed readback. In the sampled frame, the watched root was reached all **64** times through the contents operation. The table counts uses by the abstract input of the operation. A new input has no cached plan, and a failed guard reexecutes the ordinary operation.

| Discovery pass | Uses of watched root | Reused | Guard failed | New input |
|---|---:|---:|---:|---:|
| 1 | 16 | 10 | 3 | 3 |
| 2, when the root widened | 16 | 14 | 1 | 1 |
| 3 | 16 | 16 | 0 | 0 |
| 4 | 16 | 16 | 0 | 0 |

A plan is scoped to the current class frame and its input. Reads that invoke additional alias queries, touch foreign or global storage, allocate roots or cells, or change tracked analysis state use the ordinary evaluator. Calls and stores still execute at their original points. Alternative-set reclamation clears all recorded plans. Shadow mode recomputes the result and compares the ordered read records on each proposed hit. [Probe](read-region.inc) · [Installation hooks](prepare-region.py)

## Checks and interpretation

The path and load probes matched discovery, validation and provenance fingerprints, Wasm, and diagnostics on frozen Blot2. Across all class bodies, shadow mode checked **611** path uses and **551,096** loads with zero mismatches. The scoped run also matched the entire earlier ordered trace, with the same storage and alias updates between reads. [State and counters](read-regions.json)

The broad load probe matched **10,061** output comparisons against v2026.4-12 and recorded zero unexpected failures in default or memory64 conformance. Plain upstream Goose agreed on all seven fixture verdicts. In default and forced-class modes, all **42** fixture runs matched the corresponding control state. The three class-lifetime unit tests, frozen Blot2 and its Fibonacci build, and the archived §5.2 diagnostic also matched. Qualification suppressed only the probe’s counter lines before comparing outputs. [Verification](read-region-verification.json.gz)

Each guard executes at a read already reached by the current walk. The broad variant still enters the same class bodies, dispatches the same AST outside those paths, and runs call binding and effect delivery. Many skipped loads are cheap in the ordinary evaluator, which already caches alias overlays and short-circuits singleton reads. The timings measure the complete guard-and-replay strategy, including instrumentation.

| Cold Blot2 load probe | Trials | Paired wall change | Paired CPU change | Paired lifetime change |
|---|---:|---:|---:|---:|
| All class bodies, unpinned | 7 | +9.4 ms | +22.4 ms | +16.3 ms |
| All class bodies, CPUs 0–7 | 9 | +27.4 ms | +18.6 ms | +23.7 ms |
| Same probe with reuse disabled under both labels, CPUs 0–7 | 9 | −12.0 ms | +3.9 ms | −8.7 ms |

Each number is the median of within-round differences. Pinned median wall times were 1,845 ms with reuse disabled and 1,879 ms with it enabled. The path-only and function-scoped runs had mixed wall and CPU changes. Host variation was larger than the expected isolated change on a single function. [All timing samples](read-region-samples.json.gz)

A smaller candidate would cache only the expensive loads under an existing guard. It has lower implementation cost, with savings limited to the subset where a stronger guard is cheaper than recomputation. For the architectural question, the next meaningful unit is a **region that includes calls and their ordered effects**. A test at that level should count entire AST and call-mapping work avoided, and compare intermediate caller assignments, live bindings, effects, and final results. The earlier **577 ms** of certificate-free reevaluation measures work to investigate. These experiments have yet to demonstrate savings on that scale. [Certificate profile](../lifetime-discovery-graph/README.md#why-whole-bodies-still-run)

The follow-up exercised both whole-call reuse and a prepared continuation with ordinary bindings and effects. [Call-region experiment](call-regions.md)

## Reproduce

Build the private probe using the [earlier recipe](README.md#reproduce), then run `prepare-region.py "$scratch/selfhost"` immediately after `prepare.py` and before emitting C. Use the same frozen Blot2 source and stdlib. The [raw samples](read-region-samples.json.gz) pin the probe, reference, sources, Clang and load. The compiler runs natively, with eight jobs, and emits direct Wasm64 with Goose `-O0` and no build cache.

```sh
python3 "$results/region-probe.py" \
  --reference build/snapshot81/from-80/goosew --probe "$scratch/goosew" \
  --entry build/blot2-head-probe/compiler-goose/src/main.goose \
  --source-tree build/blot2-head-probe --stdlib build/snapshot79/stdlib-190ba2e \
  --units loads --frame 1967 --watch-root 33243 --fingerprints --events \
  --output "$scratch/read-regions.json"
```

Remove the frame and root filters and use `--modes reference control fast --rounds 7` for the whole-build measurement. For the pinned repeat, prefix the command with `taskset -c 0-7` on a host where those CPUs are distinct physical cores and use `--modes control control-repeat fast --rounds 9`. For fixture and app checks, use `verify.py --read-regions loads` with the same hosts as the store probe.
