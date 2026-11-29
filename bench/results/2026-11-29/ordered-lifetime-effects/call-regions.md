# Reusing regions that contain lifetime calls

The prepared-call experiment reused **31,376 argument and class maps** in frozen Blot2. These prefixes covered **117,639 syntax nodes** in the supported argument trees. The ordinary continuation still ran **607** assumption checks, **1,557** body entries, and **6,680** effect replays at those calls. A whole-call variant that tried to omit the continuation failed shadow checks at the larger table size.

The sampled `substituteNode` frame reused **26** prefixes and still made **8** body entries and **24** effect replays. The probe matched all **156** intermediate call checkpoints covering target frame, parent, destination, binding liveness and summary revision. It also matched the earlier **4,764** read, write and alias-store events and the discovery, validation and provenance fingerprints.

## How the two variants work

**Whole call.** Record the argument reads and one instruction for each settled class call. A successful guard reissues the reads and dependency edges at their original positions and returns the cached lifetime value. The guard requires the callee to have been checked in the current pass and checks the ordinary assumption and replay certificates. Calls that enter an active cycle, change bindings, or need effect replay take the ordinary path. The initial screen reused only **32** calls across Blot2 and zero in the sampled `substituteNode` frame. In that frame, 63 of 96 attempted regions first failed at an assumption check. With 65,536 plan slots shadow mode reached many more candidates and reported **41** mismatches. [Whole-call implementation](call-region.inc) · [Setup hooks](prepare-call-region.py)

All 41 shadow mismatches occurred in pass five. In the eight traced examples, the ordinary evaluator returned the same lifetime value and ran fewer recorded dependency operations. In `solveObligations`, the first ten records matched and the old plan retained three extra records. In `reference`, the old plan retained a storage read where the ordinary evaluator next recorded the callee edge. Reusing the value alone would have missed these differences in the dependency transcript. [First divergences](call-region-divergence.json)

**Prepared call.** Stop recording after the evaluator has prepared arguments, selected an existing class frame, and built its input map and depth ranks. On a hit, execute the recorded read marks, restore the map, and enter the ordinary class-call continuation. It checks assumptions, binds and enters the callee, and replays its ordered effects using current storage as needed. The prototype supports direct calls with a bounded argument tree. It falls back for new or active class frames and leaves builds with lifetime-island caching on the ordinary path. [Prepared map implementation](prepared-region.inc) · [Continuation extraction](prepare-call-prefix.py)

A 2,048-slot screen reused only **51** prepared calls across the frozen workload. Raising the budget made the experiment large enough to test end-to-end. The large configuration retained **162,260** map entries and **661,163** read records in the final attempt. No map or depth arena limit was hit. Shadow mode checked **31,376** prepared maps without a mismatch. [Raw evidence](call-region-samples.json.gz)

## Whole-build cost and verification

The nine-round pinned run measured median within-round changes of **+70.1 ms wall**, **+62.2 ms CPU**, and **+71.7 ms lifetime analysis**. The same-binary control, with reuse disabled under both labels, measured **+25.6 ms wall**, **+22.3 ms CPU**, and **+32.7 ms lifetime analysis**. Median cold wall times were **1,823 ms** with reuse disabled, **1,866 ms** in the identical control repeat and **1,905 ms** with prepared-call reuse. The prepared mode includes recording and checking the prefix dependencies, and rebuilding scratch maps for the continuation. It preserved effect execution and showed no cold-build savings. [Pinned samples](call-region-samples.json.gz)

With the larger table, the prepared-call probe matched **10,061** output comparisons. Default and memory64 conformance had zero unexpected failures. Three class-lifetime unit tests, **42** fixture runs, and **six** frozen Blot2 application runs passed. The application checks include the previously archived grow-shrink diagnostic and the byte-identical Fibonacci build. Plain upstream Goose agreed on the seven fixture verdicts. [Verification](call-region-verification.json.gz)

For a smaller change, the existing signature path could reuse cheaper map setup where the evaluator already has the arguments. This has less implementation and memory cost and addresses a slice of call setup. The larger change would need an evaluation model that schedules body work, assumption updates, bindings and effect delivery together. The current results establish the cost and correctness limits of reusing call preparation with separate guards. They leave the potential gain from that wider solver unmeasured.

The follow-up replayed whole stable bodies and measured the work that moved from the final discovery pass into validation. [Discovery schedule experiment](discovery-schedule.md)

## Reproduce

Use the frozen Blot2 source and native Clang 23 `-O2` toolchain from the [read-region experiment](read-regions.md#reproduce). After `prepare.py` and `prepare-region.py`, apply `prepare-call-region.py` and `prepare-call-prefix.py` to the scratch `selfhost` tree. Then emit C and build the probe before running the following from the repository root.

```sh
taskset -c 0-7 python3 "$results/region-probe.py" \
  --reference build/snapshot81/from-80/goosew --probe "$scratch/goosew" \
  --entry build/blot2-head-probe/compiler-goose/src/main.goose \
  --source-tree build/blot2-head-probe --stdlib build/snapshot79/stdlib-190ba2e \
  --units prepared --plan-entries 65536 --modes control control-repeat fast \
  --rounds 9 --output "$scratch/prepared-bench.json"
```

For the selected frame, use `--units prepared --plan-entries 65536 --frame 1967 --watch-root 33243 --fingerprints --events --call-order` with the default three modes and zero timed rounds. For the rejected variant, use `--units calls --plan-entries 65536 --fingerprints --modes control shadow --allow-mismatches`. The optional `prepare-call-diagnostics.py` hook logs the first differing ordered records.
