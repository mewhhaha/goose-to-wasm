# Snapshot 104 (`v2026.6-15`)

This release targets Goose `v2026.6`. It includes [#56](https://github.com/mewhhaha/goose-to-wasm/pull/56) and updates the compiler version, bootstrap seed and profile.

## Changes since `v2026.6-14`

At `-O2`, direct Wasm can keep an immutable record read from an array in local variables. The compiler reads the fields when the program saves the record, so later changes to the array leave the saved value intact. The optimization covers eligible records of up to 32 bytes and 16 fields. Taking the address or requiring a frame mapping retains the existing fallback.

In [Surf's string comparison](https://github.com/mewhhaha/goose-to-wasm/issues/55), a seven-field descriptor occupied 30 bytes. Most comparisons needed only its length. Loading fields into locals eliminated the temporary copy. On Linux x64, four million comparisons took 28.69 ms before the change and 18.04 ms after it in wtime. In V8 they took 39.01 ms and 20.50 ms. These are isolated medians from eight alternating pairs on the development revisions. [The PR](https://github.com/mewhhaha/goose-to-wasm/pull/56) gives the tool versions, controls and separate browser measurements.

## Bootstrap

Start from [Snapshot 103](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-14/bootstrap) with the new sources, Clang 23 and LLVM 23 on Linux x86-64.

```sh
r=$PWD/build/release104
.venv/bin/python selfhost/bootstrap.py --verify --cc clang-23 --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
.venv/bin/python scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata --preview-build "$r/preview" --output "$r/training"
```

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `4c5ab6f30552996b850c6bcc11af5717b914d777151f595a3a9b3ac11bd1bf54`. Verify that the uncompressed seed and the profile identity match this digest. Check the compressed seed, source bundle and profile hashes, then copy the six files from `$r/training/bootstrap` into `bootstrap/`. Record the parent and both generation hashes in [seed.json](../../../../bootstrap/seed.json) and replace machine-specific path prefixes in the proof with placeholders.

## Qualification

The [release bootstrap](bootstrap-default.json) used the trained profile and reproduced the seed C digest. [PR qualification and differential testing](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50837329893) passed before merge.

The [local qualification report](qualification.json) covers the release version built from `892ae34c` with the new seed and version edits. The merge commit has the same source tree as that PR revision. Run `scripts/qualify.py --since v2026.6-14 --jobs 12` with `CC=clang-23`, the previous Linux x64 package as `--baseline` and the Wasmtime host available.

| Check | Result |
|---|---|
| Standard contracts | 11,783 passed |
| Memory64 contracts | 4,797 passed |
| Native runtime | 58 checks passed |
| Compiler output comparison with v2026.6-14 | 10,881 comparisons, no differences |
| Small records and multiple return values | All 7 tests passed |

The original report records a failed unit stage. The nested build directory was too deep for the compiler to locate the repository's Wasmtime and Node runners. Two test methods reported four failures. Staging `goose-wasmtime` and `run_wasm.mjs` next to the compiler, with `host/web` next to `bin`, resolved all four without changing compiler code. The [complete unit rerun](unit-rerun.txt) passed with 353 tests executed and 14 skipped.

The [Surf engine](https://github.com/mewhhaha/goose-surf/commit/1d350435f2c2310a8f71b80004e3edbcc8abc280) built with this compiler and wtime `v0.18.26` reproduced the tested Wasm and native library byte for byte. All ten cold and warm screenshots across five navigation pages matched the Clang control.
