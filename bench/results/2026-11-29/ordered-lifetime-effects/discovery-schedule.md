# Scheduling the end of lifetime discovery

Two same-input counterfactuals tested how much work a class scheduler could avoid on frozen Blot2. One replays the recorded state changes of 77 stable class bodies. The other skips the final discovery pass. Both preserve the measured discovery, validation and provenance fingerprints, emitted Wasm, diagnostics and Fibonacci build on this input. They use facts obtained from a complete reference execution. [Verification](schedule-verification.json)

## Replaying stable bodies

In the penultimate discovery pass, the ordinary evaluator entered **1,027** class bodies. The probe recorded and replayed **77** of them that had no child body entry or new revision, root, cell, exit, or alternative set. Those bodies recorded **5,683** callee dependencies. The replay performed **1,610** ordered operations, including 672 liveness transitions, 306 stores to live contents, 165 callee scheduling assignments, 336 initialization marks, and 131 binding updates. The original class prologue and epilogue still executed. The probe restored the dependency stacks and activation flags consumed by the epilogue. [Tape implementation](schedule-tape.inc) · [Raw tape](schedule-blot2-tape.txt.gz)

All 77 frame IDs also occurred in the earlier pass-four profile. Their exclusive class evaluation time totaled **6.3 ms** in that separately instrumented run. This identifies the gross scope of this particular test. A reusable tape would also need a runtime proof that each activation sees compatible inputs and that any productive child or effect still executes in order. This probe replays a reference for the exact pinned input and checks the observed scheduler position, frame, revision, and set count. [Original profile](../lifetime-discovery-graph/certificates.events.gz)

| Pinned tape run | Pairs | Paired pass-four change | Paired cold wall change | Paired CPU change |
|---|---:|---:|---:|---:|
| Tape enabled | 7 | −3.2 ms | −38.3 ms | −27.2 ms |
| Tape enabled, independent repeat | 9 | −2.5 ms | −6.1 ms | −5.4 ms |
| Same binary with tape disabled in both labels, independent repeat | 9 | +4.3 ms | +19.7 ms | +14.2 ms |

The measured change in the affected pass was about 3 ms in both runs. Much of the first run’s wall difference occurred before the tape ran. The independent repeat leaves the whole-build effect within the observed variation. Applying the tape and also omitting the final pass took a paired 11.1 ms more wall time in the first run. [Tape samples](schedule-samples.json.gz)

## Skipping the confirmation pass

Discovery makes **198,391**, **31,413**, **3,604**, **5**, and **0** revisions over five passes. The fourth pass adds summary entries in `constrainProduct`, `forward`, and `packPolyCaptures` and widens two roots in `recordPattern`. It also changes six caller assignments and two results. The fifth pass changes none of the recorded boundary facts. Stopping after pass three emits the same Wasm and diagnostics on this input, while the discovery and validation fingerprints differ. Stopping after pass four reproduces all three final fingerprints. [Pass and revision trace](schedule-samples.json.gz)

The validation-instrumented five-round repeat showed **55.4 ms less discovery time** and **57.6 ms more validation time**, paired. It measured **+10.5 ms wall** and **−4.6 ms CPU** for the complete cold build. The identical-binary control measured **+3.7 ms wall** and **−5.5 ms CPU**. The earlier independent nine-round screen also showed more work after discovery. [Paired samples](schedule-samples.json.gz)

| Validation operation | Full discovery | Stop after pass four | Extra |
|---|---:|---:|---:|
| Class body entries | 11,432 | 11,790 | 358 |
| Effect replays | 20,864 | 23,270 | 2,406 |
| Assumption rechecks | 2,667 | 2,965 | 298 |

The frame-level trace matched the **358 extra validation entries** one for one to the **358 entries in the skipped discovery pass** by both frame and function node. Validation kept every entry made by the full run. The final pass was therefore paying for work that the existing checker otherwise performs during validation. [Frame comparison](schedule-entry-comparison.json)

Advancing the pass number manually left these counts unchanged. Clearing the assumption certificates alone after a full discovery run triggered **6,041** extra assumption checks and **25.2 ms** additional validation time in the paired repeat. Body and replay counts stayed the same in that variant. Carrying valid proof state from discovery into validation matters even when the final facts match. [Cache reset variants](schedule-samples.json.gz)

The smaller opportunity is to preserve the useful discovery proofs that validate unchanged call inputs across the phase boundary. It has a bounded implementation scope and addresses the time spent rechecking those assumptions. The wider scheduler must also account for body entries and mapped effects that move into validation when earlier work is skipped. A proof for the five late updates alone would leave that transferred work in place. The experiments measure the costs of removing these portions of discovery and do not establish a gain from a wider solver.

## Reproduce

Use the native Clang 23 `-O2` scratch build and frozen Blot2 inputs from the [call-region experiment](call-regions.md#reproduce). Apply `prepare.py` and `prepare-schedule.py` to a private copy of `selfhost`. For the tape build also apply `prepare-schedule-tape.py`. For the validation timing build apply `prepare-schedule-validation.py` to the copy with the first two hooks only. Its optional `--entries` switch adds an untimed frame-level trace.

```sh
taskset -c 0-7 python3 "$results/schedule-probe.py" \
  --probe "$scratch/goosew" --source-tree build/blot2-head-probe \
  --entry build/blot2-head-probe/compiler-goose/src/main.goose \
  --stdlib build/snapshot79/stdlib-190ba2e --library \
  --trace --modes full stop-4 stop-3 --match stop-4 \
  --output "$scratch/trace.json"
```

With the tape build, use `--trace --tape "$scratch/blot-tape.txt" --modes tape-record full tape tape-stop --match tape tape-stop`. For timing, keep the recorded tape and use `--tape "$scratch/blot-tape.txt" --modes full full-repeat tape --rounds 9 --match full-repeat tape`. With the validation timing build, use `--modes full full-repeat stop-4 advance forget-assumptions --rounds 5`. The compiler runs natively and emits direct Wasm64 at Goose `-O0` with eight jobs and no build cache. The separate `verify-schedule.py` runs the emitted Blot2 binary through `goose-wtime-aot` to compare the Fibonacci Wasm.
