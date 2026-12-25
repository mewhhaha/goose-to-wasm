# Snapshot 115 (`v2026.6-26`)

This release targets Goose `v2026.6`. Small encryption messages take 22 to 35% less time, and very large programs compile about 4% faster with several jobs.

## Changes since `v2026.6-25`

- **Rotates and byte swaps in recursive functions (#88).** At `-O2`, functions marked `recursive` now hold `rotl`, `rotr`, `clz`, `ctz`, `popcnt` and byte swaps as instructions. They used to call a helper each time.
- **Large compiles.** With several jobs, the back end of a large program starts from a copy of the checker's tables, and first looks for the functions and globals that anything uses. Both steps now run on every thread.

## Bootstrap

Start from [Snapshot 114](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-25/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../snapshot-114/README.md#bootstrap), with `build/release115`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `ce12ffec72ecb8b14a1ca65dad7d8c96030a7b568479605a1d005e7256d5bde5`. The profile's SHA-256 is `a46dd6b36cd6ec524a27c41ac3a072a719151c373f1e5098c5b26fece5304ffd`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `3344f9cbcc19fadf4323ba09a391d1ec0fa3c344aad81a63e4ad8f5254c1d2f9`).

## Comparison with the published `v2026.6-25` Linux build

All times come from the same four-core cloud machine.

### Encryption

Nanoseconds per 64-byte message in goose-crypto's `tests/bench.goose`, medians of 15 alternating runs. Both programs use goose-crypto's own flags and the published `wtime-aot` v0.18.53. [Raw data](encryption.json)

| | `v2026.6-25` | `v2026.6-26` | Change |
|---|---:|---:|---:|
| ChaCha20-Poly1305 | 2,407 | 1,562 | −35% |
| HMAC-SHA1 | 3,534 | 2,564 | −27% |
| AES-256-GCM | 3,667 | 2,676 | −27% |
| AES-128-GCM | 3,326 | 2,517 | −24% |
| HMAC-SHA256 | 3,159 | 2,461 | −22% |

SHA-256, SHA-512 and BLAKE2b don't change beyond noise.

### Large programs

`goosew` compiling itself to Wasm64, milliseconds, medians of 40 to 60 alternating runs:

| Jobs | `v2026.6-25` | `v2026.6-26` |
|---|---:|---:|
| 1 | 1,042 | 1,047 |
| 2 | 627 | 604 |
| 4 (default here) | 496 | 474 |

### Examples

The ten example programs are byte for byte the same, 125,957 bytes in all. Each compiles in the same time as before within 4%, 3 to 11 ms. [Raw data](examples.json)

## Where a large compile spends its time

One compile of `goosew` by itself with four jobs took 537 ms before this release's change. Milliseconds from the start, from marks printed by a test build:

| Step | From | To |
|---|---:|---:|
| Read and parse | 0 | 48 |
| Check types | 48 | 186 |
| Check lifetimes, beside the steps below | 186 | 436 |
| Copy the tables (now on every thread) | 186 | 207 |
| Validate and collect facts | 207 | 225 |
| Optimize functions, on one thread | 225 | 289 |
| Prove bounds | 289 | 310 |
| Find what is used (now on every thread) | 310 | 340 |
| Plan the output | 340 | 375 |
| Emit Wasm, on every thread | 375 | 506 |
| Write the file and exit | 506 | 537 |

Type checking is the longest step that the rest has to wait for, and most of it runs on one thread. Optimizing functions on several threads would save at most 40 ms.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime, WABT and the published `wtime-aot` v0.18.53.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 398 run, 11 skipped, none failed |
| Backend tests | 152 run, 4 skipped, none failed |
| Output compared with `v2026.6-25` | 10,885 builds, 1 differs |

The one that differs is `goosew`'s own C. A compiler with #88 alone gives the same C, so the difference comes from #88, and the change to large compiles alters no output.

`tests/test_linux_host.py` and `tests/test_portable_host.py` pass with this release's `goosew` as well, x64 and ARM64 (under qemu).
