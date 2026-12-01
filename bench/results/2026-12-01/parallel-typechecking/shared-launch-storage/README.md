# Move the independent Blot2 workers' snapshot off the ordered path

At launch 9721, both workers can borrow the launch image from
storage prepared during the compiler's ordinary allocations. This
removes all 15,548 copied pages from snapshot setup in the measured
control. It also changes the coordinator's writable mappings and
raises its system CPU time. A second implementation keeps the
coordinator's anonymous allocations and builds the guarded image
inside the first worker while the coordinator checks the predecessor.
Both approaches install the two checkpoints and preserve the
ordered state, specializations, and outputs.
[Independent-worker reference](../independent-early-complete/README.md).

## Borrow the startup allocations

The slot inventory identifies each of the 15 tables included in
the independent launch plan. The full configuration backs all
selected windows as the allocator opens each corresponding native
region. It reduces launch staging from 8.03 ms to 0.21 ms at
the medians. Converting the shared mappings to private mappings
and sealing their backing is a separate sub-millisecond operation.
Both workers compare against read-only aliases of the same original
bytes. The two ordered audits match 39 and 37 tables and all typed
nodes. The page validator also checks the bytes skipped through
the clean file-page shortcut.
[Slot inventory](slots.log.gz) · [Full borrowing audit](borrow-smoke.log.gz).

The partial configuration backs checker scratch ranges and leaves
program tokens, nodes, types, and symbols in their anonymous
coordinator allocations. It borrows about 104 MB at launch and
copies 8,822 pages. The prototype uses the same guarded image
code for the unbacked program tables.
[Scratch plan](scratch-plan.txt) · [Partial installation](scratch-smoke.log.gz).

Seven rotating rounds use one Clang 23.1.5 `-O2` executable,
frozen Blot2 and stdlib inputs, and CPUs 0–7 of a Ryzen 7 7800X3D.
Every compile emits direct Wasm64 at `-O0 --jobs 8` without a
compiler cache or a Wasm host. All Wasm and warning hashes match.
A preliminary harness assigned the backing-plan index to the round
field. The corrected run records a distinct round for every arm.

| Launch image | Setup median | Paired change through second return vs copied | Paired cold change vs ordinary |
|---|---:|---:|---:|
| Copied guard image | 8.03 ms | | −6.87 ms |
| All backed windows | 0.21 ms | +9.75 ms | +84.96 ms |
| Backed checker scratch | 4.64 ms | +5.19 ms | +65.78 ms |

Full backing adds 11.89 ms of coordinator system CPU through the
second demand at the paired median versus copying. It also adds
31.97 ms during lifetime analysis at that median. The phase screen
does not isolate the lifetime change from run-to-run host variation.
The setup saving by itself does not carry through the full check.
[Matched runs](borrow-matched.json) · [Paired summary](borrow-matched-summary.json).

## Stage the guarded copy in the first worker

The coordinator forks the first worker before reading and copying
the snapshot plan. That child stages the same guarded file image,
then launches the other checker. Both checkers use private writable
views at the compiler's ordinary addresses. The first child replaces
its inherited selected mappings with its copied views. The second
inherits the prepared file and installs its own views. The coordinator
keeps its existing mappings and starts the ordered predecessor as soon
as it has forked the first worker.

This implementation uses Linux `CLONE_PARENT` so the coordinator can
wait for both terminal checkers. The kernel records the second PID
in shared memory with `CLONE_PARENT_SETTID`. The coordinator collects
it after reaping the launcher, including on early rejection. The
ordinary owner and packet pipes retain their adoption rules.

The 1/4/8-job output matrix matches checked IR, Wasm, and diagnostics.
Both ordered audits pass and the mixed audit runs `complete` in order
after installing `initOpen`. Removing the node reads rejects the
first worker and falls back without installing. Using the old streamed
page plan installs `initOpen`, then rejects `complete` at the omitted
token page. Both fallback builds emit the exact output and warnings.
[Output proof](async-proof.json) · [Worker-one rejection](async-first-fallback.log.gz) ·
[Worker-two rejection](async-second-fallback.log.gz).

In eleven matched rounds the coordinator's setup interval, including
its first fork in the asynchronous arm, is 7.00 ms shorter at the
paired median. After that, the immediate predecessor takes 22.00 ms
at the asynchronous median and 17.82 ms in the synchronous control.
Both packets remain ahead of demand. `complete` is 7.49 ms early
with asynchronous staging and 11.94 ms early with synchronous
staging. The full window changes by +0.81 ms at the paired median,
with an interval from −0.88 to +3.21 ms. It remains 4.48 ms faster
than ordinary checking through that window.
[Matched phase runs](async-phases.json) · [Paired summary](async-phases-summary.json).

## Release the launcher's original pages during copying

Each copy lane drops its original range after writing the immutable
bytes. This releases the launcher's reference to those anonymous
pages while the coordinator continues to use its original addresses.
Ranges omitted from the plan remain guarded in the workers. If setup
fails after any original pages were dropped, the launcher exits and
only the coordinator performs the fallback.

The seven-round screen compares four and eight copy lanes with
and without early release. Each worker arm still installs both
checkpoints and produces identical Wasm and warnings. Early release
returns about 39,580 launcher pages in typical runs.

| Launch mode | Snapshot staging median | `complete` ahead of demand | Paired window change vs synchronous copy |
|---|---:|---:|---:|
| Synchronous, eight lanes | 8.26 ms | 12.62 ms | |
| Asynchronous, eight lanes | 8.77 ms | 5.98 ms | −1.14 ms |
| Asynchronous, four lanes | 10.88 ms | 5.09 ms | +3.05 ms |
| Asynchronous release, eight lanes | 9.91 ms | 6.04 ms | +1.40 ms |
| Asynchronous release, four lanes | 11.52 ms | 3.33 ms | +1.40 ms |

Eight-lane early release reduces coordinator system CPU through
second demand by 5.54 ms at the paired median. The measured total
checking window remains within a few milliseconds of the copied
configuration. The 39-table and 37-table ordered proof passes with
four copy lanes and early release.
[Copy-lane runs](copy-lanes.json) · [Paired summary](copy-lanes-summary.json) ·
[Four-lane proof](release-smoke.json).

## Cold direct Wasm64 and qualification

The 25-round plain repeat rotates ordinary checking, the synchronous
copy, and asynchronous copying with eight-lane early release. All
75 runs match the pinned output and warnings. Every worker run installs
both checkpoints, replacing 2,043 ordered body checks.

| Arm | Wall median | Paired change vs ordinary | Wins of 25 | Resampled median interval |
|---|---:|---:|---:|---:|
| Ordinary | 1,506.87 ms | | | |
| Synchronous copy | 1,490.80 ms | +1.30 ms | 12 | −37.37 to +26.43 ms |
| Asynchronous copy and early release | 1,510.52 ms | +5.29 ms | 12 | −42.64 to +31.82 ms |

Against the synchronous copy, early release saves 2.63 ms through
the second return at the paired median, with a resampled interval
of −3.65 to −0.34 ms. Its cold change is +7.98 ms, with an interval
from −11.41 to +25.82 ms. A repeatable end-to-end speedup remains
unproven.
[Cold runs](cold.json) · [Paired summary](cold-summary.json).

The early-release variant passes the full ordered and installed
1/4/8-job matrix. Both worker failure paths preserve the exact module
and warnings. Removing the startup node arena also exercises the
ordinary copied image and preserves both ordered audits.
[Early-release proof](release-proof.json) · [First rejection](release-first-fallback.log.gz) ·
[Second rejection](release-second-fallback.log.gz) · [Borrowing fallback](borrow-fallback.log.gz).
With the workers disabled, all 10,061 corpus output and diagnostic
comparisons match the previous compiler. [Ordinary equivalence](ordinary-equivalence.json).

The smaller improvement is the measured 2.63 ms through the joins
from the asynchronous release configuration. It requires a launcher
and guarded image, and its small checking gain does not establish a
cold benefit. The bulk-copy and release results bound the return from
changing where the same launch bytes are materialized.

The larger path is to accumulate body edits and newly allocated rows
in worker-local storage while the parser and declaration pass supply
an immutable view. With that split, coordinator writes and temporary
checker indexes need not share one region with the worker's input.
This changes the checker representation and requires validating read
versions, effects, and ordered specialization ID assignment. The next
comparison should keep the exact two-checkpoint audit and measure
how much of the approximately 16–17 ms of additional coordinator
system CPU remains after removing the shared mutable mappings.

## Reproduce

Generate `restore.c` and `measure-restore.py` as described in the
[independent-worker experiment](../independent-early-complete/README.md#reproduce).
Set `experiment` to this report and `tmp` to scratch. Use the existing
independent `dual-pages.txt` for `plan`.

```sh
python3 "$experiment/prepare.py" "$tmp/restore.c" "$experiment/slots.log.gz" "$plan" \
  "$tmp/launch.c" --scratch-plan "$tmp/scratch.txt" --fallback-plan "$tmp/fallback.txt"
python3 "$experiment/async-image.py" "$tmp/launch.c" "$tmp/async.c"
python3 "$experiment/release-source.py" "$tmp/async.c" "$tmp/release.c"
python3 "$experiment/runner.py" "$tmp/measure-restore.py" "$tmp/measure-launch.py"
python3 "$experiment/release-runner.py" "$tmp/measure-launch.py" "$tmp/measure-release.py"
for source in launch async release; do
  clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
    -o "$tmp/goosew-$source"
done
```

The generated C digests start with `cd73d261e2cf`, `9cb9e4d40c01`,
and `711e51a36908`. The executable digests start with `330f89989109`,
`8da3650d8182`, and `5f931082e6d8`. Use the same frozen inputs, shared
flags, independent root arguments, and affinity as the previous
experiment. Add `--stream-snapshot file --stream-plan PLAN
--first-join writers --restore-prepare-pages full` for positive runs.

- To regenerate the slot trace, run the earlier `goosew-restore` with
  `--arena-slots --only install --plain-output` in `measure-launch.py`.
  The archived scout did not run terminal page repair.
- To reproduce the backing screen, use `goosew-launch` and
  `--compare-startup-plan PLAN --compare-startup-plan scratch-plan.txt
  --profile-parts --serial-spans --prefix-trace --rounds 7 --no-proof`.
  Use `--startup-plan PLAN --validate-mirror-pages --only trial
  --plain-output` to verify full borrowing. Use `--startup-plan
  scratch-plan.txt --borrow partial --validate-mirror-pages --only install
  --plain-output` to verify partial borrowing.
- For the asynchronous phase runs, use `goosew-async` with
  `--compare-async-snapshot --profile-parts --serial-spans --prefix-trace
  --rounds 11 --no-proof`. Use `--async-snapshot --rounds 0
  --plain-output` for its proof matrix.
- For the two failure paths remove terminal page repair, add
  `--async-snapshot --only install --plain-output`, and supply
  `--expect-sparse-reject` with `without-node-reads.txt` or
  `--expect-second-guard-reject` with the earlier
  [streamed plan](../stream-adoption/stream-pages.txt).
- For the copy-lane screen, use `goosew-release` with
  `measure-release.py` and `--compare-copy-lanes --profile-parts
  --serial-spans --prefix-trace --rounds 7 --no-proof`.
  `--async-snapshot --async-copy-jobs 4 --async-release --only trial
  --plain-output` reproduces the four-lane audit.
- Summarize successful timing series with
  [phase-summary.py](../stream-adoption/phase-summary.py).

The plain comparison uses `--compare-async-snapshot --async-release
--rounds 25 --no-proof --plain-output` on `goosew-release`.
Use `--async-snapshot --async-release --rounds 0 --plain-output`
for the selected proof. Add `--async-release` to the two earlier
failure commands to verify fallback with dropped originals. To
exercise fallback from startup backing, use `goosew-launch` with
`--startup-plan fallback-plan.txt --borrow copied --only trial
--plain-output` and the full independent snapshot plan.
