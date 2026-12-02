# Resume the early Blot2 checker across late declarations

Both checkpoints now install from `validateModuleBodies` at call
635492. The second worker consumes the completed ancestor summaries
without reopening their partially typed bodies. Ordered state, checked
IR, emitted Wasm and warnings match at one, four, and eight jobs. The
prepared build is 23.72 ms slower at the paired cold median.

The [combined schedule](../combined-compile/README.md) installs
`compile` ahead of these two checkpoints in the same build.

## Forward the missing declaration records

The [earlier cut](../validate-bodies-cut/README.md) traced both false
cycles to active coordinator frames. It found two return roots that
name symbols allocated after launch. Looking up the symbols by name
token, type, declaration, owner, slot and flags in the worker at first
use found no match.

The worker now copies the complete declaration record when that lookup
misses. Only an ordinary local with inherited type, owner, declaration
and name is eligible. The copy is detached from lexical and name
indexes and uses the worker's own symbol ID. Both return lists share
one local ID for root 76087. The coordinator compares the unchanged
detached row and complete canonical row before translating any root.
It retains the authoritative symbol and indexes. A conflicting join
alias rejects the packet.

In the dense trace, the first receipt has 620 effects and 200 return
roots, and the second 622 and 233. The first call imports the two
declarations in about 62 µs including the effects and roots. The second
call reuses the first declaration and installs its summary in 27 µs.
The coordinator finished the two producer bodies about 18 ms after
launch in that run.
[Implementation](declarations.c) · [Trace](ordered-wasm8.log.gz).

## Verify both ordered returns

Six dense trials compare 39 and 37 tables for Wasm, or 40 and 38 for
checked IR, with zero differences. The Wasm audit covers 1,455,202
and 1,546,751 checked nodes. Both joins preserve specialization
order and the expansion ledger. A body checked in order would add
341 specializations at `initOpen` and 710 at `complete`.
The installations replace the same previously measured
[2,043 ordered body entries](../../../2026-11-30/parallel-typechecking/streamed-checkpoints/README.md).
The mixed audit installs the first result before comparing the second.

Six separate installations match the pinned checked IR, Wasm, and four
warnings. The checks run at 1, 4 and 8 jobs. These are frozen-workload
proofs for the experimental launch.
[Proof matrix](proof.json) · [Mixed audit](mixed.log.gz).

The guarded prepared image repeats both ordered audits and all six
output checks. Changing the expected type of a copied declaration at
the second join rejects that packet. The earlier packet stays installed
and serial checking of `complete` emits the exact Wasm and warnings.
The rejection probe uses a separate build. With the experiment disabled,
10,061 corpus outputs and diagnostics also match the preceding compiler.
[Guarded matrix](stage-proof.json) · [Injected mismatch](reject.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Rebuild and compare the guarded snapshot

The earlier launch has a different page inventory. A new guarded
copy plan uses both workers' reads at all three job counts and both
output modes. The timing runs use one Clang 23.1.5 executable,
frozen Blot2 and stdlib inputs, and CPUs 0–7 of a Ryzen 7 7800X3D.
The eight-job workload compiles cold to direct Wasm64 `-O0` without
a compiler cache or a Wasm host.
[Page inventory](inventory.log.gz) · [Copy plan](pages.txt).

In seven rotating phase rounds, touching the image before parsing
reduces launch staging from 9.43 to 8.08 ms at the per-arm medians.
Both packets are ready before demand at the median, by 15.93 ms for
`initOpen` and 13.52 ms for `complete`.

| Snapshot configuration | Paired time through second return vs ordinary | Paired pure checking change |
| --- | ---: | ---: |
| Copy at launch | −0.51 ms | +6.75 ms |
| Allocate file ranges early | +0.81 ms | +9.37 ms |
| Touch file pages early | −2.46 ms | +4.60 ms |

The touched-image interval through the second return is −6.61 to
−0.80 ms. The interval for full pure checking is −2.42 to +13.29 ms.
[Phase runs](prepared-phase.json) · [Paired analysis](phase-summary.json).

The separate plain cold comparison alternates the touched image with
ordinary checking over 25 rounds. All 25 parallel runs install both
results. All 50 runs match the pinned Wasm and warnings. The ordinary
and parallel wall medians are 1,599.27 ms and 1,618.83 ms. The paired
difference is +23.72 ms, with a resampled interval from +0.94 to
+42.83 ms and seven parallel wins.
[Cold run](cold.json) · [Paired analysis](cold-summary.json).

## Stage the file in the launcher

The asynchronous control puts the same guarded copy in the first
worker. The coordinator's setup interval falls by 7.72 ms at the paired
median over nine rounds. It then spends 3.40 ms more in the immediate
predecessor and 5.80 ms more at the second join. The paired change
through the second return is +1.54 ms against synchronous staging,
with a resampled interval from −3.93 to +9.16 ms. Every worker run
installs both checkpoints and emits the same Wasm and warnings.
[Schedule screen](async-phase.json) · [Paired analysis](async-summary.json).

Splitting table application across helpers at the ordered join changes
the second join by +0.22 ms and the full window by +2.32 ms at the paired
medians in a separate seven-round screen. The comparison uses the
synchronous touched image in both worker arms. All 14 worker runs
install both results and reproduce the output and warnings.
[Application comparison](apply-phase.json) · [Paired analysis](apply-summary.json).

Both packets are ready before their ordinary calls. Moving the launch
again mainly adds slack at these two joins. A smaller experiment can
start noncanonical join work when the packet arrives and measure the
remaining serial application. The synchronous touched-image second
join takes 18.21 ms in the phase screen, including canonical work
that still needs the ordered coordinator.

The larger path is to schedule more bodies from the same immutable
input, and let individual calls resume with guarded declarations
and summaries. The earlier serial trace measured 39.6–41.5 ms in
the `compile` subtree. That work is large enough to investigate against
the observed cold gap, while translation and contention would reduce
the available gain. The small handoff here establishes which semantic
inputs must become available at such a boundary.
[Serial trace](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md#locate-serial-work-worth-moving).

## Reproduce

Start with `receipt-roots.c` from the
[earlier cut recipe](../validate-bodies-cut/README.md#reproduce).
It has SHA-256 prefix `0b859e07e377`. Set `probe` to this report
and `tmp` to scratch storage.

```sh
python3 "$probe/declarations.py" "$tmp/receipt-roots.c" "$tmp/declarations.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/declarations.c" -lm -ldl -o "$tmp/goosew-declarations"
```

The generated source and executable have SHA-256 prefixes
`c6ba8990a206` and `68c7f8ba76ac`. Set
`GOOSE_EARLY_FRONTIER_IMPORT=1 GOOSE_EARLY_FRONTIER_DECLARE=1`.
Use the earlier launch report's base arguments, including
`--launch 635492 --first-join writers --stream-pack both`, its
root inputs, launch runner, and frozen sources.

- For the dense proof run each combination of `--only trial` and
  `--only install`, `--output-kind ir|wasm`, and `--only-jobs 1|4|8`.
  Add `--plain-output`. Run the mixed audit with `--only audit-second`.
- Generate the inventory with `--stream-inventory --rounds 0
  --plain-output`. Run
  [plan.py](../../../2026-12-01/parallel-typechecking/independent-early-complete/plan.py)
  with the trace, output, and
  [replica-plan.py](../../../2026-12-01/parallel-typechecking/compile-predecessor/replica-plan.py).
- For prepared runs add `--stream-snapshot file --stream-plan pages.txt
  --restore-prepare-pages full`. Use `--compare-pair-images fallocate
  touch --profile-parts --serial-spans --prefix-trace --rounds 7
  --no-proof` for the phase comparison.
- Use `--pair-image touch --rounds 25 --no-proof --plain-output` for
  the cold comparison. Summarize both with [summarize.py](../prepared-pair/summarize.py).
- Use `--compare-async-snapshot --profile-parts --serial-spans
  --prefix-trace --rounds 9 --no-proof` for the asynchronous comparison.
- Use `--pair-image touch --compare-split-apply --profile-parts
  --serial-spans --prefix-trace --rounds 7 --no-proof` for the
  parallel application screen.
- For the alias rejection, run `reject.py` on the generated C.
  Build that source at `-O0` and use the dense install command.
  The normal install runner flags the missing second checkpoint.
  Verify the fallback and dense proof records with `proof.py`.
