# Continue the late Blot2 CLI check from later worker checkpoints

The `prepare` worker reuses enough inherited checker state to reduce
the CLI probe from 2,291 to 447–451 specializations. It still finishes
87.44 ms after ordinary demand at the paired median. The largest
repeat is `compileWithStaged`, which the first worker has already
checked before the later worker can see the result.
[Timing summary](summary.json) · [Declaration overlap](tokens.json).

## Reuse the later worker image

The [first-worker continuation](../late-cli-slice/README.md)
separates packet acceptance from worker exit. The new probe uses the
same handoff after either `complete` or `prepare`. The chosen worker
makes its file-backed append windows private once its original
packet is sealed. It then uses the actual inherited writer binding
to check the generic dependency CLI `process<S>` call. There is no
new process or snapshot copy. The coordinator still checks that CLI
body normally and reaps the optional worker at compiler shutdown.
[Generator](build.py) · [Continuation](continue.c) · [Runner](runner.py).

Both cuts work with the same guarded later-worker mirror, and
dense smoke tests give identical frame and key counts. The requested
CLI body adds 83 specialization keys, 321 frames and four warnings on
the ordered path. All 83 keys occur in order within both traces'
worker keys. The extra rows prevent direct installation.

| Worker providing the starting state | Added specializations | Added frames | Extra rows with a prior ordered declaration token |
| --- | ---: | ---: | ---: |
| First compile worker | 2,291 | 5,290 | 2,144 of 2,208 |
| `complete` | 922 | 2,948 | 835 of 839 |
| `prepare` | 447 | 1,818 | 359 of 364 |

This comparison pairs extra rows by source declaration token.
Different instantiations can have the same token.
[Complete key trace](late-checkpoint-sparse-complete.log.gz) ·
[Prepare key trace](late-checkpoint-sparse-prepare.log.gz).

## Measure cold compilation

Seven matched rounds use the same Clang 23.1.5 `-O2` executable
on CPUs 0–7 of the Ryzen 7 7800X3D. A fresh process compiles
frozen Blot2 and stdlib to direct Wasm64 `-O0 --jobs 8` with no
compiler cache or Wasm runtime. All 21 builds install the four
original packets and match the Wasm and warning hashes.

| Continuation | Worker check | Finish after demand | Paired pure check change | Paired wall change |
| --- | ---: | ---: | ---: | ---: |
| None | | | | |
| After `complete` | 159.98 ms | 123.64 ms | −2.62 ms | +23.15 ms |
| After `prepare` | 111.71 ms | 87.44 ms | −1.96 ms | +6.81 ms |

The `prepare` worker has 22.36 ms from the start of its optional
check to ordinary demand at the median. It misses all seven
deadlines. Cold differences against the same four-packet path
range from −50.32 to +35.76 ms. The output matrix separately
matches checked IR, Wasm, and warnings for both cuts at one, four,
and eight jobs. The optional checks leave the coordinator's
output path intact.
[Cold runs](late-checkpoint-timing.json) · [Output proof](proof.json).

## Find the repeated dependencies

The frame traces match declarations by source token against the
archived ordered checker. In the `prepare` worker, 98.78 ms of
exclusive body time goes to declarations the ordered checker has
already finished before it enters the CLI specialization. Those
declarations are absent from the ordinary CLI body trace. This is
an attribution by declaration, which includes different instances
of a generic declaration.

| Disjoint repeated body | Inclusive time after `prepare` | Frames |
| --- | ---: | ---: |
| `compileWithStaged` | 65.49 ms | 871 |
| `load` | 18.40 ms | 234 |
| `validate` | 9.63 ms | 214 |
| `schema` | 4.88 ms | 159 |

The ordered trace places the later worker launch at call 635492,
27.64 ms before the coordinator reaches its first worker's
`compile` demand at call 9854 in the first run. That first worker
already checked node 660704, `compileWithStaged`. The two later
workers inherit the earlier state and repeat the body when the
CLI reaches it.
[Frame attribution](frames.json) ·
[Prepare frames](late-checkpoint-tree-prepare.frames.gz) ·
[Complete frames](late-checkpoint-tree-complete.frames.gz).

The first frame logger wrote to stderr alongside the coordinator
and split one of its multi-write records. The output verifier
rejected that trace. The recorded frame samples use separate files
for each process and both builds match the reference Wasm and
warnings.
[Rejected trace](rejected-stderr-trace.log.gz) · [Trace generator](tree.py).

## Forward the first worker's completed dependency

The optional receipt takes `compileWithStaged` from the first worker
after it finishes checking. The consumer can use the completed
signature, ordered effects, and return roots while it checks
the CLI. Both sides check the input shape before recording any
facts. The probe leaves the coordinator's output authoritative.
[Receipt generator](receipt.py) · [Receipt code](receipt.c).

The strict receipt declines at the first effect, a mutating borrow
rooted at symbol 53,240. The root is a local at slot 1 with shared
type ID 12. Its declaration node 1,069,978 and owning function
node 1,069,974 both exceed the first snapshot's node limit
of 1,067,531. Matching only roots with already shared declaration
and owner IDs declines at the same row. The original packets, Wasm
and warnings still match in both runs.
[Strict guard](late-checkpoint-receipt-strict.log.gz) ·
[Declared-root guard](late-checkpoint-receipt-declared.log.gz).

The owner-key probe identifies the local's owning `some<T>`
specialization by template 14,122 and its inherited binding, then
finds the local by source token, type, flags and slot. The existing
owner in the `prepare` worker supplies a unique match. The worker
installs all 35 effects and checks 871 fewer frames in the key
sample. It retains all 83 ordered CLI specialization keys in order,
with additional rows still present. The first owner-key run hit an
assertion because the receiver used the wrong width for the
environment-head array. The corrected guard reads its i64 entries.
[First receiver failure](rejected-owner-width.log.gz) ·
[Accepted receipt trace](late-checkpoint-receipt-owner.log.gz).

In seven rotating rounds the receipt applies every time. Worker
checking drops from 115.24 to 50.04 ms at the mode medians, with a
paired saving of **67.79 ms**. Its result finishes 23.04 ms after
ordinary demand at the median. Against the continuation without the
receipt, the paired cold wall change is +2.68 ms. Against the
four-packet control it is +6.18 ms. All 21 builds match the reference
Wasm and warnings. Separate checked IR and Wasm runs at one, four,
and eight jobs each apply the receipt and match outputs and warning
hashes. The coordinator still checks the CLI body.
[Matched runs](late-checkpoint-receipt-timing.json) ·
[Receipt proof](receipt-proof.json).

The incremental path is to forward the remaining `load`,
`validate`, and `schema` dependencies. They account for 16.97,
9.62, and 4.29 ms of disjoint repeat checking in the receipt trace.
The archived ordered trace reaches all three inside `initOpen`.
It creates `load` from template 1,012,772 and `schema` from
template 900,733. A receipt at the `load` boundary could cover more
than one repeated branch. The measured pool is about 31 ms, leaving
roughly 8 ms for forwarding, validation, and ordered installation
if all that duplicate work can be removed. This is a timing estimate.
[Remaining worker frames](late-checkpoint-tree-receipt.frames.gz).

The architectural path is to give completed bodies stable identities
for their specialization, locals, and effects when they publish.
Then a pending worker can resume when that dependency is complete.
This would reduce both repeated checking and the copy burden. It
changes how the checker stores durable local information and would
need exact ordered adoption before it could replace the CLI check.

## Reproduce

Generate `late-cli-defer.c` and `measure-late-cli.py` from the
[first-worker continuation](../late-cli-slice/README.md#reproduce).

```sh
python3 "$probe/build.py" "$tmp/late-cli-defer.c" "$probe/continue.c" "$tmp/late-cli-checkpoints.c"
python3 "$probe/runner.py" "$tmp/measure-late-cli.py" "$tmp/measure-late-checkpoints.py"
python3 "$probe/tree.py" "$tmp/late-cli-checkpoints.c" "$tmp/late-cli-tree.c"
python3 "$probe/receipt.py" "$tmp/late-cli-tree.c" "$probe/receipt.c" "$tmp/late-cli-owner-root.c"
for source in late-cli-checkpoints late-cli-owner-root; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-dispatch-$source"
done
```

The main generated C hash begins `e233939ef327` and its executable
hash begins `10a6df0b9d75`. The receipt variant starts with
`bffc098d640c` and `6559fb7464a8` respectively. Use the same frozen
inputs, launcher and node-only plan as the first-worker continuation. Set
`GOOSE_FIRST_CLI_BINDING=18606:898614:253:8:422059`.

- For the timing, use `--compare-late-cli-checkpoints both` in place
  of `--compare-late-cli-harvest` with `--rounds 7`.
  Use the receipt executable and `--compare-late-cli-receipt` for
  the receipt timing series.
- For the key samples and matrix, set `GOOSE_FIRST_CLI_SLICE=complete`
  or `prepare` with the single-arm launch arguments. Add
  `GOOSE_FIRST_CLI_KEYS=1` for the key samples. Add
  `--late-cli-dense-workers` for the dense comparison.
- For frame traces, use the receipt executable with
  `GOOSE_FIRST_CLI_TREE=PATH`. Compress the two files `PATH.P` and
  `PATH.W` together. Supply the archived ordinary
  `relocation-directory/trace-1.tsv.gz`, the pinned Wasm function
  statistics, and the compressed frame files to `frames.py`.
- For the receipt, use the same executable with
  `GOOSE_FIRST_CLI_SLICE=prepare`, `GOOSE_FIRST_CLI_RECEIPT=1`
  and `GOOSE_FIRST_CLI_KEYS=1`. Toggle the root checks with
  `GOOSE_FIRST_CLI_DECLARED_ROOTS=1` and
  `GOOSE_FIRST_CLI_OWNER_ROOTS=1`.
- Name the output matrix reports
  `late-checkpoint-proof-JOBS-KIND-CUT.json` and pass their
  directory to `proof.py`. Use `receipt` for the cut name with
  the owner-key receipt enabled and pass `--receipt` for that
  proof. Use the adjacent first-worker
  `summarize.py` and `tokens.py` on the timing and key reports.
