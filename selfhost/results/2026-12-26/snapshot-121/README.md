# Snapshot 121 (`v2026.6-32`)

This release targets Goose `v2026.6`. Direct Wasm at `-O2` has shorter code for arrays and small records. Encryption gains most: P-256 in goose-crypto takes 26 to 29% less time. Compile time is level with `v2026.6-31`.

## Changes since `v2026.6-31`

- **Arrays and records are built where they end up** ([PR 108](https://github.com/mewhhaha/goose-to-wasm/pull/108)). An inlined function that returned `u64[5]`, or a struct with one, built the value in one place and copied it to a second and often a third. Array literals that give every element skip clearing and length checks.
- **Fewer and shorter memory accesses** ([PR 109](https://github.com/mewhhaha/goose-to-wasm/pull/109)). `[x; n]` with an `x` that isn't constant is filled in place. The bytes of one number written to neighbouring elements become one store. The offset of `a[3]` or `s.v[3]` goes into the load or store.
- **Small arrays become variables** ([PR 110](https://github.com/mewhhaha/goose-to-wasm/pull/110)). Arrays of up to 16 numbers that are only used at constant places need no memory. A function of up to 480 cost units is inlined when an array passed to it then needs no memory, 200 is the usual limit.

## Bootstrap

Start from [Snapshot 120](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-31/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release122`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `bc1fb4c1553c19dad8e87fc618f165f90f3368575aca4913a572fdd3042f2434`. The profile's SHA-256 is `7e5bf551935d353a8157bbc71dea49fe98e0a0e3acf33a29bca3181ec282718e`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `c86c68f295ee29e9ceee438ab5b63ac50ee0545bab483aacf40be0a846e9a659`).

## Speed of goose-crypto

Nanoseconds, best of 5 alternating runs on one cloud machine. Both modules were compiled to machine code with wtime-aot v0.18.56 for x86-64-v3.

| Operation | `v2026.6-31` | `v2026.6-32` | Change |
|---|---:|---:|---:|
| P-256 shared secret | 436,985 | 322,035 | −26% |
| ECDSA P-256 sign | 482,610 | 353,651 | −27% |
| ECDSA P-256 verify | 552,920 | 394,247 | −29% |
| HMAC-SHA-256, 1,200 bytes | 5,414 | 4,961 | −8% |
| ChaCha20-Poly1305, 1,200 bytes | 4,726 | 4,366 | −8% |
| HMAC-SHA-1, 1,200 bytes | 7,059 | 6,682 | −5% |
| AES-128-GCM, 1,200 bytes | 14,043 | 13,432 | −4% |
| ChaCha20-Poly1305, 16 KB | 46,891 | 45,234 | −4% |
| X25519 | 85,767 | 87,791 | +2% |

SHA-256, SHA-512, BLAKE2b, Ed25519, and AES and HMAC with 16 KB are within 2%.

## Size of the Wasm

Bytes at `-O2` with 64-bit memory.

| Program | `v2026.6-31` | `v2026.6-32` | Change |
|---|---:|---:|---:|
| goose-crypto's benchmark | 100,817 | 96,788 | −4.0% |
| goose-surf's native host | 1,809,592 | 1,801,651 | −0.4% |
| scriptw | 11,938,049 | 11,922,913 | −0.1% |

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 13 runs in random order. `v2026.6-18` and `v2026.6-31` are the published Linux builds, `v2026.6-32` is the release bootstrap. The row `goosew` itself compiles the sources of `v2026.6-2`, so that only the compiler differs between columns. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-31` | `v2026.6-32` | Against `-31` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 481 | 280 | 279 | 0% | −42% |
| goose-surf's native host | 2 | 482 | 290 | 283 | −2% | −41% |
| goose-surf's native host | 1 | 578 | 431 | 418 | −3% | −28% |
| scriptw | 4 | 846 | 472 | 478 | +1% | −43% |
| scriptw | 2 | 842 | 603 | 603 | 0% | −28% |
| scriptw | 1 | 1072 | 894 | 900 | +1% | −16% |
| `goosew` itself | 4 | 395 | 341 | 348 | +2% | −12% |
| `goosew` itself | 2 | 517 | 459 | 464 | +1% | −10% |
| `goosew` itself | 1 | 722 | 786 | 798 | +2% | +11% |

Take differences of up to 3% as noise. With one job, `goosew` itself still takes longer than with `v2026.6-18`. The [clean-up pass over finished functions](../../2026-12-25/tidy-wasm/README.md) from `v2026.6-25` is most of that.

## Qualification

`scripts/qualify.py --units-pass never` ran on the sources of PR 110 without its last fix. One of 580 tests failed: `test_compiler_compiles_itself` found a redundant conversion, which warns. The last commit removes it, and the test passed when run again. The whole script did not run again on the release's sources. Instead, the release build was compared with the qualified one.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| Conformance | PR 110 before its last fix | 11,787 / 11,787 passed |
| Direct Wasm64 conformance | the same | 4,799 / 4,799 passed |
| Native checks | the same | 58 steps passed |
| Unit and backend tests | the same | 580 run, 15 skipped, 1 failed, fixed since |
| That test, the array tests (`test_wasm_sroa_multivalue`) and `test_job_counts` | release | passed |
| Same bytes and messages as the qualified build | release | 5,396 test files at `-O0`, `-O2`, `-O2` with 64-bit memory and as C, none differ |
| Same bytes with 1, 2, 3, 4 and 8 jobs | release | scriptw, goose-surf's host and browser, `goosew` |
| Random programs with arrays and records, against `v2026.6-31` | PRs 108 to 110 | about 24,000, none differ |

The conformance case that compiles natively in three units (`--units-pass`) was left out: this release doesn't change how C is split.
