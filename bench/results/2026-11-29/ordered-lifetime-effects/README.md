# Ordered storage transfers in lifetime discovery

Reusing a store’s abstract value did not speed up cold Blot2 compilation. Across seven paired runs, the experimental compiler took **1,732 ms** with reuse enabled and **1,721 ms** with it disabled. The median within-pair difference was **+14.7 ms**. Shadow mode checked **221,531** reused partitions against fresh computations with zero differences. The experiment lives in this directory and the production checker is unchanged. [Blot2 timings](cold-blot2.json) · [Shadow checks](blot2-chain.json)

## What the prototype reuses

An exact store splits the incoming references into those that came from its own storage and everything else. It also joins what is being stored into what the destination could already hold. The prototype memoizes those operations inside discovery for local and class-owned roots. The key contains the root, the incoming alternatives and the exactness flag. Reusing the join also requires identical contents immediately before the store. The checker still publishes each contents change, offers effects to callers, and updates live contents and alias stores in order. Global stores, normal validation, and class frame scheduling use the existing code. The memo is cleared when alternative set IDs can be reclaimed.

On cold Blot2 the probe reached **456,517** transfers. **205,208** could reuse both the split and the join. Another **16,323** could reuse the split only. Only **737** transfers in the shadow run produced a nonempty own-storage partition. Most hits saved an already cheap or cached join while still paying for AST evaluation, effect propagation, and the new lookup. [Probe](ordered.inc) · [Installation hooks](prepare.py)

## An observed read, write, and reread

The earlier certificate profile identified a class frame for Blot2’s `substituteNode` that reruns in discovery after reading and writing the same storage. In pass 2, the first observed read of that root saw the entry contents. The following transfer widened the contents and introduced an alias store. Fifteen subsequent reads of the root saw both updated facts. The live contents stayed unchanged. In passes 3 and 4, all sixteen reads started with the widened state and every observed store to that root was already covered. [Earlier attribution](../lifetime-discovery-graph/hot-frames.json) · [Ordered replay](blot2-chain.json) · [Raw trace](blot2-events.json.gz)

`chain.py` follows the contents and alias-store writes separately and checks the reaching values at each recorded read in the three activations. This is one sampled root, and the trace records the contents examined by the read sites separately from the filters, calls, and bindings they feed. Reusing a larger region would require representing those consumers and tracking the effects of calls before a later read executes. The next architectural experiment is to lower one such region to explicit read, transfer, and call operations, then measure how much body evaluation a change to one reaching value actually forces. That is the path with room to address the **248 ms** read-then-write cohort and the **130 ms** alias-store cohort from the instrumented profile. Those are gross costs, with no demonstrated savings yet. A smaller change to the existing external-root and folded-global checks has lower implementation cost and at most about **65 ms** of directly attributed work to address. [Certificate profile](../lifetime-discovery-graph/README.md#why-whole-bodies-still-run)

The follow-up executed guarded read regions across that dependency change and measured their whole-build cost. [Read-region experiment](read-regions.md)

## Paired results and correctness

The reference is the unprofiled fixed-point v2026.4-12 binary. Control and fast modes run the same probe binary with different reuse settings. All three compilers ran in a rotating order with the first round excluded. The compiler runs natively and emits direct Wasm64 at Goose `-O0` with eight jobs and no compiler cache. The probe was built with Clang 23.1.5 `-O2`, without PGO. Reported paired changes are medians of the within-round differences.

| Cold workload | Reference | Probe control | Probe fast | Paired change |
|---|---:|---:|---:|---:|
| Blot2 | 1,701 ms | 1,721 ms | 1,732 ms | +14.7 ms |
| Selfhost | 458 ms | 451 ms | 460 ms | +8.6 ms |

On Blot2, lifetime analysis took a paired **12.0 ms** longer and process CPU time a paired **5.4 ms** longer. All measured binaries emitted identical Wasm and diagnostics per input. Control, shadow and fast also matched pass-boundary, validation, and provenance fingerprints on frozen Blot2 and seven focused cases in default and forced-class modes. All fixture verdicts matched plain upstream Goose at `1838de4`. Running the emitted Blot2 compiler through `goose-wtime-aot` produced identical Fibonacci Wasm in all modes. The archived grow-shrink rejection at `cb1e9e15` retained the same diagnostic and state fingerprints. [Blot2 samples](cold-blot2.json) · [Selfhost samples](cold-selfhost.json) · [Verification](verification.json)

The fast probe matched **10,061** output comparisons against v2026.4-12. Default conformance passed **10,790 of 10,801** cases, memory64 conformance passed **4,771 of 4,779**, and both runs matched the known gaps. All three class-lifetime unit tests passed. The harness enabled fast mode and stripped the probe’s `ORDEREDSTORE` counter line before comparing diagnostics. [Qualification results](qualification.json)

## Reproduce

From the repository root, use the production sources at `ed9b9cd`. Copy them to a scratch directory before applying the probe.

```sh
results=bench/results/2026-11-29/ordered-lifetime-effects
scratch=$(mktemp -d)
cp -r selfhost "$scratch/"
ln -s "$PWD/native" "$PWD/stdlib" "$scratch/"
python3 "$results/prepare.py" "$scratch/selfhost"
(
  cd "$scratch"
  /path/to/v2026.4-12/goosew selfhost/main.goose --stdlib stdlib --target native -O2 -o seed.c
  clang-23 -std=gnu11 -O2 seed.c -lm -ldl -pthread -o goosew
)
python3 "$results/measure.py" \
  --reference build/snapshot81/from-80/goosew --probe "$scratch/goosew" \
  --entry build/blot2-head-probe/compiler-goose/src/main.goose \
  --source-tree build/blot2-head-probe --stdlib build/snapshot79/stdlib-190ba2e \
  --library --jobs 8 --rounds 7 --output "$scratch/cold-blot2.json"
```

For the ordered trace add `--modes control shadow fast --trace-frame 1967 --fingerprints --rounds 0` and run `chain.py` on the resulting JSON. The frame ID belongs to this frozen input and compiler. `verify.py` takes the probe, plain upstream Goose, `goose-wasmtime`, and `goose-wtime-aot`. The data files record source, stdlib, and binary digests.
