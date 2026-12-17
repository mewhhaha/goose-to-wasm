# Snapshot 97 (`v2026.6-8`)

The single-unit GNU/Linux x86-64 compiler [requests transparent huge pages](../../../../selfhost/compiler_regions.c) for its own default data regions after a 512 KiB prefix. The vendored runtime and generated programs are unchanged. Use `GOOSEW_HUGE_PAGES=0` before starting a compiler or daemon to opt out. The policy also checks visible cgroup v2 hard limits and skips promotion below 1 GiB.

## Performance

The [controlled comparison](../../../../bench/results/2026-12-17/compiler-pages/README.md) used the same Snapshot 96 seed and atomic-counter profile for both builds. It saved 7.71–8.79% on Ryzen and 16.17–31.80% on four hosted guests. Peak memory grew by about 90 MiB on Ryzen and 140 MiB on the guests.

For the local release build, [six paired measurements](instructions.json) gave 4.565 billion retired user-mode instructions for both Snapshot 96 and 97 on Ryzen. The [first timing window](partial.json) admitted one of five pairs at the two-CPU background limit, too few for a timing claim. Across all five attempts, median minor faults fell from 50,360 to 21,684. These diagnostics include busy runs. Every build of the frozen `aeb051c` sources produced the expected Wasm digest.

To repeat, use [pairs.py](../../../../bench/results/2026-12-17/compiler-pages/pairs.py) with `s96=path/to/old s97=build/bin/goosew --rounds 12` and a fresh output filename as the first argument. The separate [instruction runner](../../../../bench/results/2026-12-17/atomic-training/compare_profiles.py) used `--instructions-only --pairs 6`. Its historical labels `before` and `atomic` identify Snapshot 96 and Snapshot 97 respectively. Both used atomic profile training.

## Bootstrap

1. Start with the bootstrap files from [6699d11](https://github.com/mewhhaha/goose-to-wasm/tree/6699d11850dfdf5867c9bc88b3b6d0413383c162) and the stable version in `selfhost/driver.goose`. Run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/from-prev`. The two generations in the [proof](../../../../bootstrap/proof.json) must match.
2. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/from-prev --output build/training`. Verify every source against the frozen bundle. Record the parent and generation digests in [seed.json](../../../../bootstrap/seed.json) and install the compressed seed, source bundle, proof and profile files in `bootstrap/`.
3. Run `python3 scripts/bootstrap.py --verify --cc clang-23`. The [bootstrap report](bootstrap-default.json) confirms profile use and byte-identical C output. Linux packaging trains a fresh profile on the runner.

## Qualification

The [local qualification](qualification.json) used Clang 23.1.5, GCC 16.2.1, Node 24.22.1 and the release sources. Plain upstream Goose v2026.6 accepted the compiler sources. To repeat with an executable built from the previous release, run

```sh
python3 scripts/qualify.py --output-dir build/qual97 --baseline build/old/goosew \
  --since v2026.6-7 --units-pass always --jobs 12
```

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | All 54 steps passed |
| Output equivalence against v2026.6-7 | All 10,730 comparisons matched |
| Unit suite | [280 passed](unit-tests.log), [one passed separately](tsc-test.log) with TypeScript 5.9.3 |
| Additional native C and Wasm peephole tests | All nine passed |

The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists. The Linux and portable Wasm64 compilers produced identical Wasm for `examples/squares.goose`, which printed `sum=140`.
