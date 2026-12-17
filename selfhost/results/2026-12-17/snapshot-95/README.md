# Snapshot 95 (`v2026.6-6`)

## Changes since Snapshot 94

- [#23](https://github.com/mewhhaha/goose-to-wasm/pull/23) distributes parallel parsing and native compilation across workers and increases the portable compiler’s capacity.
- [#42](https://github.com/mewhhaha/goose-to-wasm/pull/42) handles asynchronous web frames and reduces copying in queues and in-memory files.
- [#43](https://github.com/mewhhaha/goose-to-wasm/pull/43) restores Python 3.11 and 3.12 native builds, includes the Node runner in native archives and checks extracted packages.
- [#44](https://github.com/mewhhaha/goose-to-wasm/pull/44) keeps checks from writing build artifacts, refreshes manifests and indexes repeated diagnostics.
- [#45](https://github.com/mewhhaha/goose-to-wasm/pull/45) sizes split C units by generated function bytes.
- [#46](https://github.com/mewhhaha/goose-to-wasm/pull/46) speeds up match checking, field lookup and import resolution.
- [#47](https://github.com/mewhhaha/goose-to-wasm/pull/47) lowers byte comparisons and global fills directly and omits unused Wasm helpers.

The [release measurements](../../../../bench/results/2026-12-17/v2026.6-6/README.md) cover compiler builds, small programs, diagnostics, imports, queues, file appends and runtime kernels.

## Bootstrap

Plain Goose v2026.6 rejected the first candidate at the parallel parse call in `load_sources`. Clearing the hash table during a resize could shrink storage while the parser context still held a reference. The release resets occupied slots and grows the table without shrinking it. The initial candidate and its training profile were discarded.

1. With the Snapshot 94 bootstrap files in place, run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/snapshot95/from-prev`. Compare the two generated C files in the [proof](../../../../bootstrap/proof.json).
2. Freeze the matching `next-generation.c` and the sorted source, standard library and native files with zero timestamps. Record their digests, the parent and both generation hashes in [seed.json](../../../../bootstrap/seed.json).
3. Set the profile identity to the new seed digest. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --output build/snapshot95/training`. Copy the trained `profile.json` and `profile.profdata` from its `bootstrap` directory.
4. Run `python3 scripts/bootstrap.py --verify --cc clang-23`. The [bootstrap report](bootstrap-default.json) records profile use, source agreement and identical C output from successive generations.

## Qualification

The [qualification run](qualification.json) used the release changes on top of `58addb2`, Clang 23.1.5 for bootstrap and GCC 16.2.1 for native contracts. The output baseline was a separate build of merged `58addb2` before the version bump and rehash change. The [previous release](../../2026-12-16/snapshot-94/README.md) supplied the performance baseline.

```sh
python3 scripts/qualify.py --output-dir build/qual95 --baseline build/merged/goosew \
  --since v2026.6-5 --units-pass always --jobs 10
```

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed, including all 3,961 upstream rows |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | All 54 steps passed |
| Output equivalence | 10,730 comparisons, zero differences |
| Unit suite | 279 passed and one skipped, then the skipped test passed separately |
| Additional native C and Wasm peephole tests | All nine passed |

The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists. The web options test needed `tsc`. Running `python3 -m unittest tests.test_web_stdlib.WebSources.test_web_options` with TypeScript 5.9.3 passed. Upstream Goose v2026.6 checked the corrected `selfhost/main.goose` with warnings and no errors.
