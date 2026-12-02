# Start the Blot2 CLI worker before `prepare` encoding

Starting the CLI worker from the completed `prepare` checker state
before encoding raised packet readiness from **3 of 9** to **9 of 9**
in matched eight-job runs. The packet arrived **6.52 ms** before
demand at the median. The coordinator still checks the CLI body.
[Matched runs](cli-early-start.json) · [Analysis](summary.json).

The original worker keeps its dirty-page history and writes the
original `prepare` packet. Its child closes those publication handles,
remaps the append views privately, then checks the CLI specialization
from the same state. The original worker reaps the child. The child
receives a termination signal if its parent exits.
[Launch generator](early.py) · [Comparison runner](runner.py).

## Cold direct Wasm64

Nine rotating rounds use the same Clang 23.1.5 `-O2` executable,
frozen Blot2 and stdlib, and CPUs 0–7 of the Ryzen 7 7800X3D. Each
round uses a fresh compiler process and direct Wasm64 `-O0 --jobs 8`
with no compiler cache or Wasm runtime. All 27 builds install the
original four checkpoints and reproduce the pinned Wasm and warnings.

| CLI launch | Ready at demand | CLI worker check | Receiver staging when ready | Paired pure check change vs four checkpoints |
| --- | ---: | ---: | ---: | ---: |
| After `prepare` encoding | 3/9 | 19.51 ms | 2.50 ms | +7.07 ms |
| Before `prepare` encoding | 9/9 | 22.48 ms | 2.59 ms | +9.02 ms |

Fork and pool shutdown take **2.35 ms** at the median. Measured from
completion of the `prepare` check, the CLI worker starts **7.17 ms**
earlier at the paired median, and the coordinator reaches demand
**3.24 ms** later. The worker's own body takes **3.76 ms** longer
while it overlaps encoding. The ready packet's observed lead ranges
from **4.75 to 11.45 ms**.

The early arm's cold wall change is **−3.17 ms** at the paired median
versus the four-checkpoint control. Its individual changes range from
−123.11 to +182.34 ms. The series does not establish a cold speedup.
[Timing trace](cli-early-start.log.gz).

Early-launch audits independently compare all **51,135** staged node
rows against the ordinary check. They match checked IR at one job,
Wasm64 at four and eight jobs, and all warning bytes. Giving the
worker the wrong writer type exercises the fallback. The worker
rejects the request and the coordinator reproduces the pinned Wasm
and warnings. Both encoder and worker exit cleanly.
[One job](cli-early-proof-1.json) · [Four jobs](cli-early-proof-4.json) ·
[Eight jobs](cli-early-proof-8.json) · [Rejected request](cli-early-reject.log.gz).

## Leave temporary lists with the worker

The ordered call appends temporary integer, binding, and interval
lists. The prior snapshots showed that those tables preserve their
entry prefixes and that the persistent contextual-float list gains
no entries. The scratch probe verifies that the append ranges can
be omitted for this call. After a successful ordinary check at the
frozen entry layout, it keeps the original lengths and clears both
list cursor caches. The caller can still use the lists it owned at
entry. This operates on the three work arrays. Persistent specialization
binding rows are separate.

All six scratch runs produce the pinned checked IR or Wasm64 and
warnings at one, four, and eight jobs. They discard **24,197 rows**
covering **393,266 bytes**. This measures the amount of logical row
data that the full handoff can omit. It does not measure a change
in allocated capacity or compilation time.
[Scratch probe](scratch.py) · [Output proof](summary.json).

The incremental path is to use the extra lead to stage the needed
checker tables and test an actual bypass with a late fallback. The
previous **11.85 ms** serial body cost is the gross ceiling for this
single call. Given the **9.02 ms** measured pure-check overhead, the
budget left after removing that body is only a few milliseconds in
this configuration. A larger change would reuse a checking worker
and make completed function rows local and directly publishable,
avoiding a new fork and a full ID translation at each call. That
requires a different checker state layout and ordered publication
for effects and specializations. Its cold-build gain is unmeasured.

## Reproduce

Build `late-cli-raw.c` and the stable runner from the
[node transfer experiment](../late-cli-transfer/README.md#reproduce).
Set `probe` to this directory and `tmp` to the location of those
artifacts. Keep the same frozen inputs, launcher, and CPU affinity.

```sh
python3 "$probe/early.py" "$tmp/late-cli-raw.c" "$tmp/late-cli-early-start.c"
python3 "$probe/scratch.py" "$tmp/late-cli-early-start.c" "$tmp/late-cli-scratch.c"
python3 "$probe/runner.py" "$tmp/measure-late-cli-transfer.py" "$tmp/measure-late-cli-early-start.py"
for source in late-cli-early-start late-cli-scratch; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-dispatch-$source"
done
```

The early-start source and binary hashes begin `a96838ce9817` and
`90304edb03e1`. The scratch source and binary begin `0c76ed78afb1`
and `9bba2650f929`. Use the same `--compare-late-cli-transfer
--stable-transfer-layout` timing command and binding seed as the
node transfer experiment, with the early-start runner and executable.

For the early proofs, use the node transfer experiment's single-arm
commands with `GOOSE_FIRST_CLI_EARLY_FORK=1`. For the rejected request,
change the binding kind from `8` to `9`. For the scratch proofs, use
the scratch executable and set only `GOOSE_FIRST_CLI_SLICE=trace`
and `GOOSE_FIRST_CLI_DROP_SCRATCH=1` among the CLI options. Test both
`ir` and `wasm` at each worker count. Name the reports and compressed
traces as in this directory, then run `summarize.py` on that directory.
