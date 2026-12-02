# Move work off the first ordered Blot2 join

The three-checkpoint experiment still replaces 2,952 ordered body
checks. Moving work before the `compile` join saves small amounts in
individual phases. Moving its launch snapshot into the worker makes
the full checking window slower. The measurements below use the
same guarded payload and ordered publication as the earlier combined
schedule. [Combined schedule](../combined-compile/README.md).

## Prepare immutable join records early

The first fork normally finishes packing about 41 ms before its ordered
call. A new trace of that join places allocation matching and mapping
inside 2.61 ms of ownership work in the sample. Constructing the worker's
choice order before the owner tape is sealed moves only its part of that
work. The coordinator still builds its own choices, compares the two
orders, and assigns the canonical IDs. [First join trace](first-join-trace.log.gz).

The node directory puts the worker's inherited mutation offsets in the
packet, retaining the existing validation of the live symbol and scope
rows. The stable-scope arm enables the existing shortcut at all three
joins. Its token guard accepts at `initOpen` and `complete` in all nine
rounds. Those arms share the same fork, later image, and payload contract.
[Worker choice switch](prepare.py) · [Earlier relocation directory](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md).

Nine rotating rounds per arm run cold direct Wasm64 `-O0` at eight jobs
with the frozen Blot2 and stdlib inputs, Clang 23.1.5 `-O2`, and CPUs
0–7 of a Ryzen 7 7800X3D. There is no compiler cache or Wasm runtime.
All outputs and diagnostics match and every parallel trial installs all
three results. The table shows paired changes relative to the existing
three forks in the same executable.

| Change | First join | Pure checking |
| --- | ---: | ---: |
| Worker choice order | +0.09 ms | +2.09 ms |
| Worker node directory | −0.16 ms | −1.39 ms |
| Stable scope names | +0.63 ms | +4.10 ms |
| All three | −0.44 ms | −2.95 ms |

Publishing the choice order takes 0.19 ms in the worker at the median.
It saves 0.14 ms of matching at the paired median, with a resampled
interval from 0.11 to 0.18 ms saved. The combined pure-check interval
spans −7.00 to +4.33 ms. The remainder of the first join depends on
the ordered state and shared index construction.
[Phase runs](prepare-phase.json) · [Paired analysis](prepare-phase-summary.json).

## Give the other workers more encoder time

Only the first worker changes its table encoder in this comparison.
The ordinary parallel schedule uses four table lanes. The serial arm
uses one. The split arm gives nodes their own lane and writes other
tables in the second lane. The independent index and tag helpers retain
their existing rules. Both later workers keep their four table lanes.

| First encoder | First pack median | First packet ahead of demand | Paired interval through `complete` vs four lanes |
| --- | ---: | ---: | ---: |
| Four lanes | 12.50 ms | 40.76 ms | |
| Serial table writes | 18.26 ms | 31.65 ms | −1.07 ms |
| Split nodes and tables | 13.00 ms | 38.84 ms | −2.46 ms |

The split window's resampled interval is −4.87 to +0.27 ms. Pure
checking changes by −4.53 ms with a resampled interval of −11.38 to
+6.49 ms. Both alternatives keep the first packet available early.
[Encoder phase runs](encoder-phase.json) · [Paired analysis](encoder-phase-summary.json).

## Build the first snapshot in the worker

After the coordinator forks, the child builds and seals the same
planned copy from its inherited bytes. It installs the prepared views
at the same addresses in its own address space. The coordinator skips
the first copy and keeps its original mappings. The two later worker
launches and all canonical join checks follow the original schedule.
[Worker image generator](worker-image.py).

The coordinator's first image takes 4.25 ms at the median in the
synchronous screen. The first worker spends 6.01 ms on its image and remapping with
eight lanes, or 7.31 ms with four lanes. At each paired median, the
window from the later launch through `complete` increases by 7.28 or
6.94 ms, respectively. Their resampled intervals are +1.08 to +9.30 ms
and +1.64 to +9.48 ms. The work moved off the first launch, but the
coordinator reaches the ordered returns later. The four-lane proof
matches checked IR, Wasm, and warnings at one, four, and eight jobs.
Three ordered comparisons match 40, 39, and 37 tables, including the
specialization and expansion records.
[Image phase runs](image-phase.json) · [Paired analysis](image-phase-summary.json) ·
[Output checks](image-proof.json) · [Ordered audits](image-three-audits.log.gz).

Two single-page omissions left the output exact but still allowed the
first worker to install. Removing the node read ranges exercises the
failure path. The child's guard traps a required read, serial `compile`
runs, and both later worker packets still install. Wasm and warnings
match ordinary checking.
[First omitted page](reject-unused-page.log.gz) · [Second omitted page](reject-unused-token.log.gz) ·
[Fault plan](missing-nodes.txt) · [Rejection trace](image-reject.log.gz).

## Compare cold builds

A separate plain series rotates four configurations across 25 rounds.
Each of the 100 runs reproduces the pinned output and diagnostics.
All 75 worker runs install the three results. The extra preparation
arm combines the split encoder with worker choices, the worker node
directory, and stable scope names.

| Configuration | Wall median | Paired change vs ordinary | Resampled interval | Wins |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checking | 1,515.98 ms | | | |
| Four lanes | 1,525.57 ms | +14.92 ms | +5.33 to +24.09 ms | 6/25 |
| Split encoder | 1,530.99 ms | +14.95 ms | +0.84 to +29.54 ms | 6/25 |
| Split plus early join work | 1,521.86 ms | +13.87 ms | +0.09 to +24.68 ms | 7/25 |

Against four lanes, the split encoder changes cold time by −6.14 ms
at the paired median, with a resampled interval from −15.25 to
+13.92 ms. The combined preparation arm changes it by −3.00 ms
with an interval from −14.76 to +6.30 ms. The local improvements
leave the cold speedup target unmet.
[Cold runs](split-cold.json) · [Paired analysis](split-cold-summary.json).

The split-plus-preparation arm also passes all six installed checks
for Wasm and checked IR at one, four, and eight jobs and the three
ordered comparisons. With the experiment disabled, the executable
matches all 10,061 corpus output and diagnostic comparisons against
the preceding combined compiler.
[Output checks](split-proof.json) · [Ordered audits](split-three-audits.log.gz) ·
[Proof summary](proof.json) · [Ordinary equivalence](ordinary-equivalence.json).

## Size the remaining opportunity

The split encoder changes scheduling while keeping the existing state
and guard contracts. Its measured window improvement is on the order
of two milliseconds. The larger route is to use immutable parsed
inputs and build body-local checked rows under a separate ID space.
Previous field overlays still visited the shared row-access layer on
ordinary checked reads. A representation change needs to keep those
reads direct, then perform ordered specialization and caller-effect
publication at the boundary. The first join's 189,782 inherited node
mutations give a concrete workload for the port. The next comparison
can measure how many of those mutations become direct body-local
writes and how much ordered join work remains. The
[dense checked-field follow-up](../dense-checked-fields/README.md)
implements direct field access, fused encoding, and the original
page guards on that workload.
[Checked-field experiment](../../../2026-12-01/parallel-typechecking/checked-node-fields/README.md).

## Reproduce

Generate `predict.c` and `measure-combined.py` from the
[combined experiment](../combined-compile/README.md#reproduce). Set
`probe` to this report and `tmp` to scratch storage.

```sh
python3 "$probe/prepare.py" "$tmp/predict.c" "$tmp/prepared.c"
python3 "$probe/worker-image.py" "$tmp/prepared.c" "$tmp/worker-image.c"
python3 "$probe/runner.py" "$tmp/measure-combined.py" "$tmp/measure.py"
for source in prepared worker-image; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated sources begin with SHA-256 `954c19ffcd2b` and
`13cadce92a79`. The executables begin with `3d03663d8504` and
`eb23f50b7cfe`. Use the combined experiment's eight-core affinity,
frozen inputs, first mirror environment and two-worker run arguments.
Enable `GOOSE_EARLY_PAYLOAD_PREDICT=1`.

- Use `--compare-prepare-join` or `--compare-compile-encoders` with the
  first executable. Use `--compare-first-image` with the second. Set
  `--rounds 9 --no-proof --profile-parts --serial-spans --prefix-trace`.
- Use the second executable with `--compare-split-cold --rounds 25
  --no-proof --plain-output` for the cold series. Generate summaries
  with `parts.py REPORT PAIRED_HELPER`, using the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
- With `--first-image 4` or `--compile-encoder split --early-join all`,
  run `--rounds 0 --plain-output` for the matrix. Set the first worker
  to `GOOSE_FIRST_NATIVE_STATE=trial` and use `--only trial --plain-output`
  for all three ordered audits.
- For fallback set `GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN` to
  `missing-nodes.txt` after sourcing the first mirror environment.
  Use `--first-image 4 --expect-first-image-reject --only install
  --plain-output`.
