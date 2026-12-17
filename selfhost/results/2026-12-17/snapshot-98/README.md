# Snapshot 98 (`v2026.6-9`)

During lifetime validation, the compiler now reuses a successful check for a repeated array shrink involving eligible globals or several possible owners. It also remembers when none of the live local holders could refer to a given array type. Changed holders or liveness invalidate the result. Possible aliases still go through the ordered walk, preserving diagnostics.

## Performance

The [controlled comparison](../../../../bench/results/2026-12-17/shrink-qualification/README.md) measured proof reuse alone and with the holder cache on the same frozen Direct Wasm64 self-build. The combined prototype used 0.30–0.52% less CPU time across four runners. The elapsed-time intervals included zero. The [instrumented comparison](../../../../bench/results/2026-12-17/shrink-replay/details.md) checked analysis state and replayed all 17,035 positive holder-cache hits without a discrepancy.

## Bootstrap

1. Start with the [Snapshot 97 bootstrap files](https://github.com/mewhhaha/goose-to-wasm/tree/38e5f3ec5600ca7f1a4e258f909ff3e8467a8495/bootstrap) and Snapshot 98 compiler sources. Run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/from-prev`. The two generations in the [proof](../../../../bootstrap/proof.json) must match.
2. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/from-prev --output build/training`. Verify every source against the frozen bundle. Record the parent and generation digests in [seed.json](../../../../bootstrap/seed.json) and install the compressed seed, source bundle, proof and profile files in `bootstrap/`.
3. Run `python3 scripts/bootstrap.py --verify --cc clang-23`. The [bootstrap report](bootstrap-default.json) records profile use and byte-identical C output. Linux packaging trains a fresh profile on the runner.

## Qualification

The [local qualification](qualification.json) used Clang 23.1.5, GCC 16.2.1, Node 24.22.1, V8 13.6.233.17-node.58, Wasmtime Python 50.0.1 and TypeScript 5.9.3. Plain upstream Goose v2026.6 accepted the compiler sources with warnings. To repeat with an executable built from the previous release, run

```sh
CC=clang-23 python3 scripts/qualify.py --output-dir build/qual98 --baseline build/old/goosew \
  --since v2026.6-8 --units-pass always --jobs 12
```

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | All 54 steps passed |
| Output equivalence against v2026.6-8 | All 10,730 comparisons matched |
| Unit suite | [263 passed](unit-tests.log) and all 19 skipped tests passed separately with [optional hosts](host-tests.log), the [AOT library](ffi.log) and the [standalone AOT tool](targets.log) |
| Native C and Wasm peephole tests | [All nine passed](extra.log) |

The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists. The isolated checkout used the Python host for memory64 conformance. The [optional host binaries](hosts.txt) for the separate unit tests include a locked Rust 1.99.1 release build of the Wasmtime host, cached wtime builds with matching host source and Cargo files, and a copy of the local standalone wtime-aot tool.

The [new regression test](../../../../tests/test_holder_walks.py) checks a second shrink of an array selected from two possible owners. Plain upstream Goose agreed on both read orders. The [six large-input cases](../../../../bench/results/2026-12-17/shrink-replay/large.json) reproduced the same Wasm and diagnostics with the release compiler. Run [large.py](../../../../bench/results/2026-12-17/shrink-replay/large.py) with the Snapshot 98 compiler as `work/candidate` and the proof prototype as `version/candidate`.
