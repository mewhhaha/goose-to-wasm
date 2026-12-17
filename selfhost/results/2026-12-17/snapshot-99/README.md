# Snapshot 99 (`v2026.6-10`)

This release includes the [four-way self-build comparison](../../../../bench/results/2026-12-17/self-build-98/README.md) and names the upstream language version in the release title. The chart compares the v2026.6-9 Linux download with plain upstream Goose v2026.6. Both GitHub Actions runners built the same 82,100 lines of Goose.

The only change in the compiler sources since [Snapshot 98](../snapshot-98/README.md) is the version string in [driver.goose](../../../driver.goose). The generated C changed on one line, where the version literal and its length are stored. Language support and the runtime remain unchanged.

## Compiler measurement

Across [six alternating pairs](instructions.json) on the Ryzen 7 7800X3D, both local builds retired a median of 4.529 billion user-mode instructions for the frozen Direct Wasm64 self-build. The median paired change was −0.004%. Background load was high, so this check supports no elapsed-time claim. The [instruction runner](../../../../bench/results/2026-12-17/atomic-training/compare_profiles.py) used `--instructions-only --pairs 6`. Its historical labels `before` and `atomic` identify Snapshots 98 and 99 respectively. Both used atomic profile training.

## Bootstrap

1. Use the [previous seed](https://github.com/mewhhaha/goose-to-wasm/tree/040ae2a5b4b4e6896a4222f8c80abcbf9dcf5f52/bootstrap) with the Snapshot 99 sources. Run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/from-prev`. The two generations in the [proof](../../../../bootstrap/proof.json) must match.
2. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/from-prev --output build/training`. Compare each source with the frozen bundle. Record the parent and generation hashes in [seed.json](../../../../bootstrap/seed.json) and install the compressed seed, source bundle, proof and profile files in `bootstrap/`.
3. Run `python3 scripts/bootstrap.py --verify --cc clang-23`. The [bootstrap report](bootstrap-default.json) records profile use and byte-identical C output. Linux packaging trains a fresh profile on the runner.

## Qualification

Plain upstream Goose v2026.6 accepted the compiler sources with warnings. The [local run](qualification.json) used Clang 23.1.5, GCC 16.2.1, Node 24.22.1, V8 13.6.233.17-node.58, Wasmtime 50.0.1 and TypeScript 5.9.3. The [test hosts](hosts.txt) match Snapshot 98 by hash. To repeat with a local build of v2026.6-9, run

```sh
CC=clang-23 python3 scripts/qualify.py --output-dir build/qual99 --baseline build/old/goosew \
  --since v2026.6-9 --units-pass always --jobs 12
```

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | All 54 steps passed |
| Output equivalence against v2026.6-9 | All 10,730 comparisons matched |
| Unit suite | [All 282 passed](unit-tests.log) |
| Native C and Wasm peephole tests | [All nine passed](extra.log) |

All 3,961 upstream rows passed. The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists.
