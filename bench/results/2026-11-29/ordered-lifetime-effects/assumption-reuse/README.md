# Assumption certificate follow-up: source model and census probe

This bundle contains **a finite source-transcribed model, an observation-only Goose source generator, and a recalculation of archived samples**. No actual Goose build, fixture execution, or new timing benchmark was possible in the authoring environment. The Goose hooks are uncompiled. Production checker sources are unchanged.

## Pinned sources

- PR #13: `a6b0f154772d6f5bb9a9fd6561afc33006569140`, lifetime checker blob `d13dea85c1bdcea0f3c135a00f763722b8e88bdc`.
- Main: `8396dec9f54534fcc9e4c074845b1b1ab797c3ea`, lifetime checker blob `4f579ba78ddaf464ac2eca4cd661e32bb9de9c9b`.
- [Original report](https://github.com/mewhhaha/goose-to-wasm/blob/a6b0f154772d6f5bb9a9fd6561afc33006569140/bench/results/2026-11-29/ordered-lifetime-effects/discovery-schedule.md).

All five source replacement anchors were checked against both retrieved checker blobs, and each occurs exactly once. The generator rejects unrecognized or already modified blobs. Python syntax compilation and a synthetic generator/parser test passed. The Python proof model tests are not compiler tests.

## Tests runnable without Goose

```sh
python3 test_proof_model.py
python3 prepare_assumption_census.py --self-test
```

The model restricts q4 and q6 to canonical direct singleton roots, excluding parameter roots, class roots, global bounds, static roots, component-bearing or noncanonical maps and derived storage classes. Its 4,392 modeled comparisons had zero mismatches; it also checks fallback predicates and demonstrates an activation-sensitive parameter-root counterexample. See `model-results.json`.

## Next: run the census on a real compiler

Use a clean scratch copy of `selfhost`, `native`, and `stdlib` from one of the pinned revisions. Apply the source generator **before any other instrumentation**:

```sh
python3 /path/to/prepare_assumption_census.py "$scratch/selfhost"
```

Build using the matching bootstrap compiler and original native Clang 23 unprofiled recipe. From the scratch root:

```sh
"$seed" selfhost/main.goose --stdlib stdlib --target native -O2 -o seed.c
clang-23 -std=gnu11 -O2 seed.c -lm -ldl -pthread -o goosew
```

For the historical frozen Blot2 workload, run from the repository root with the documented frozen inputs. The PR baseline supports jobs 8 (serial lifetime validation); use jobs 1 on current main because this probe intentionally excludes parallel workers and merging. Use the same input paths for paired comparisons, and clear the compiler cache settings.

```sh
GOOSE_ASSUME_CENSUS=1 taskset -c 0-7 "$scratch/goosew" \
  build/blot2-head-probe/compiler-goose/src/main.goose \
  --stdlib build/snapshot79/stdlib-190ba2e \
  --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 \
  --jobs 8 -O0 --library --reachable-program --expansion-node-limit 1000000 \
  -o "$scratch/census.wasm" 2> "$scratch/census.log"
python3 /path/to/prepare_assumption_census.py --summarize "$scratch/census.log"
```

The census logs all ordinary validation rechecks, overlapping miss reasons, individual question evaluations, and the count of candidates that match the narrow direct-root proof at a caller-version-only miss. It checks observed state changes on candidates. It **does not skip any ordinary check**, mint portable certificates, implement fast mode, or replace full structural fingerprint and fixture qualification. The per-row logging overhead makes it unsuitable for timing. No rows is an error (e.g. env not set or current main not run with one job).

Compare outputs against the same source with the probe disabled and against an unmodified compiler; strip only `ASSUMECENSUS ` lines. Run the existing seven fixtures in default/forced-class configurations and compare discovery, validation and provenance fingerprints using the existing archived harness (adapt separately to the newer source). On current main, run the parallel determinism/diagnostics test as an independent integration regression. If a candidate changes checker facts, reject the proposed fast path. If the candidate cohort is tiny, archive the census instead of adding a certificate field. Only if the observed cohort justifies it should a versioned portable proof and complete shadow check be implemented and benchmarked.

The `archive-reanalysis.json` file contains paired medians and validation-time differences recalculated from the archived compressed samples. This is historical evidence only.
