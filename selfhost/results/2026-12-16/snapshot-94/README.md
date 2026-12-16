# Snapshot 94 (`v2026.6-5`)

## Changes since v2026.6-4

- [#22](https://github.com/mewhhaha/goose-to-wasm/pull/22) shares region save and restore loops and the byte writer within each C translation unit. Printing directly into a private buffer avoids redundant array header copies. Formatting into a caller’s array still publishes each update before the next argument runs.
- [#19](https://github.com/mewhhaha/goose-to-wasm/pull/19) fixes namespace lookup for coroutine calls, optional narrowing, linear ownership across deferred calls, array shrinking and range handling. It updates the standard library and native headers. The Node, Python and Rust hosts wait for the guest to request stdin before reading it.

## Clang measurements

The [default driver benchmark](../../../../bench/results/2026-12-16/native-c/README.md) compares `802074b` and `c941a32` on eight small programs. With the runtime cached, build time fell from 198.14 ms to 171.97 ms (13.2%). Empty-cache builds and unchanged rebuilds were about 2 ms slower.

With the same cache policy the unprofiled candidate rebuilt the frozen compiler sources at `aeb051c` in 2.12 s at `-O0` and 12.79 s at `-O2`. The driver compiled 60 program files in parallel batches. The [profiled Wasm64 and wtime-aot measurements](../../../../bench/results/2026-12-14/v2026.6-4/README.md) come from Snapshot 93. These runs predate release packaging.

## Bootstrap

1. Starting with the Snapshot 93 seed, run `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/snapshot94/from-prev`. Compare the C output of the second and third generations. The [bootstrap proof](../../../../bootstrap/proof.json) records the source digests and each generation.
2. Freeze the matching `next-generation.c` as `bootstrap/seed.c.gz`. Archive the selfhost, stdlib and native inputs listed in the proof in sorted path order with zero timestamps. Record both archives’ hashes and the generation hashes in [seed.json](../../../../bootstrap/seed.json).
3. Set the profile identity to the new C digest. Run `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --output build/snapshot94/training`. Copy the resulting `bootstrap/profile.json` and `bootstrap/profile.profdata` from that directory to the repository.
4. Run `python3 scripts/bootstrap.py --verify --cc clang-23` and check that the seed matches the sources, profile use is enabled and the compiler reproduces the seed. See the [default bootstrap receipt](bootstrap-default.json).

## Qualification

The [qualification run](qualification.json) used Clang 23.1.5, eight workers, `--since v2026.6-4` and the unprofiled compiler from `c941a32` as its output baseline. The working tree includes the version bump, frozen seed, profile and release documentation on top of `6dda1f1`. The release compiler matched the candidate on all 10,730 comparisons. The earlier comparison with `802074b` had 2,846 intentional C output differences across 1,423 inputs. Diagnostics, program output, exit codes and Wasm matched.

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed, including all 3,961 upstream cases |
| Native with three program units | 6,940 of 6,940 passed |
| Memory64 | 4,773 of 4,779 passed |
| Native runtime | 54 checks passed |
| Unit suite | 251 passed and 12 skipped |
| Additional native C and Wasm peephole tests | 9 passed |
| Rust host | 10 passed |

The remaining cases are the two documented [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json). One split-native run of `stdlib_byteset_blocks` exceeded 15 seconds and passed on the harness’s automatic retry. An initial run put the compiler five directories below the repository root, beyond its four-level host lookup. Running qualification in `build/qual94` restored host discovery and cleared the four runner failures.

Upstream Goose v2026.6 checked `selfhost/main.goose` with warnings. The README chart check passed. The Linux smoke tests checked the version, sorting example and web demo. Native, Node and the self-hosted Wasm64 compiler all produced a working squares example with output `sum=140`.
