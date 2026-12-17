# Snapshot 96 (`v2026.6-7`)

The Linux release now trains Clang with atomic profile counters. Parallel workers previously lost some increments, distorting the branch frequencies Clang used to optimize the compiler. Only the [training executable](../../../../scripts/train_bootstrap_profile.py) uses atomic counter updates. The compiler source differs from Snapshot 95 only in the version string.

## Performance

In [six paired self-builds](instructions.json) of the frozen `aeb051c` sources, the locally profiled Snapshot 96 compiler retired **4.565 billion** user-mode instructions compared with **4.875 billion** for Snapshot 95, a 6.35% reduction. Both produced identical Direct Wasm64 modules. The measurements used Clang 23.1.5 on a Ryzen 7 7800X3D, Linux x86-64, all 16 logical CPUs, `-O2 --wasm-memory64 --wasm-max-pages 4194304 --jobs auto` and no daemon.

The [low-contention timings](../../../../bench/results/2026-12-17/atomic-training/README.md) isolated the profile change on the Snapshot 95 seed. Median paired savings were 3.11% on Ryzen, 3.31% on EPYC and 2.51% on Xeon. Those timings describe the controlled comparison. Linux packaging trains a fresh profile on the runner.

## Bootstrap

1. Starting with the bootstrap files from `7ac3e88` and the stable version in `selfhost/driver.goose`, run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/from-prev`. The two generations in the [proof](../../../../bootstrap/proof.json) must match.
2. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/from-prev --output build/training`. This freezes the verified seed and source bundle before training. Check the source files against the bundle and record the parent and generation digests in [seed.json](../../../../bootstrap/seed.json). Install the generated seed, source bundle, proof and profile files in `bootstrap/`.
3. Run `python3 scripts/bootstrap.py --verify --cc clang-23`. The [bootstrap report](bootstrap-default.json) confirms profile use and byte-identical C output. Parallel scheduling can change profile bytes on retraining.

## Qualification

The [local qualification](qualification.json) used the stable version and regenerated bootstrap files on top of `7ac3e88`. The earlier [cross-platform rehearsal](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50022808797) used the RC version string. Plain upstream Goose v2026.6 accepted the stable sources with warnings and no errors.

```sh
python3 scripts/qualify.py --output-dir build/qual96 --baseline build/old/goosew \
  --since v2026.6-6 --units-pass always --jobs 10
```

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | All 54 steps passed |
| Output equivalence against v2026.6-6 | All 10,730 comparisons matched |
| Unit suite | All 280 passed |
| Additional native C and Wasm peephole tests | All nine passed |

The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists. The Linux and portable Wasm64 compilers produced identical Wasm for `examples/squares.goose`, which printed `sum=140`.
