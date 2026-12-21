# Snapshot 103 (`v2026.6-14`)

This release targets Goose `v2026.6`. It includes changes through `2298c147` and updates the compiler version, bootstrap seed and profile.

## Changes since `v2026.6-13`

- Native and Wasm coroutines keep references valid across suspension and array growth. Native indexing now samples the array view before the index expression can change it.
- `random_bytes` reports failure when the OS cannot supply all requested bytes. Discard the buffer on failure. The [upstream tracker](../../../../docs/UPSTREAM_FIXES.md) links regression tests to the reports, including the Windows bulk-copy mitigation. The original Windows Server 2025 fault remains unconfirmed.
- The [specification map](../../../../docs/SPEC_COVERAGE.md) gives direct test evidence for 600 rule groups. Both Wasm failure lists are empty. The [differential suite](../../../../docs/DIFFERENTIAL_TESTING.md) compares plain Goose, native, Wasm32 and Wasm64 at `-O0` and `-O2`.

See the separate [upstream audit and measurements](../../../../docs/qualification/2026-12-21-upstream.md) and [differential results](../../../../docs/qualification/2026-12-21-differential.md) for the development builds.

## Bootstrap

Start from the [Snapshot 102 seed](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-13/bootstrap) with the new sources. Use Clang and LLVM 23.1.7 on Linux x86-64.

```sh
r=$PWD/build/release103
.venv/bin/python selfhost/bootstrap.py --verify --cc clang-23 --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
.venv/bin/python scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata --preview-build "$r/preview" --output "$r/training"
```

[The proof](../../../../bootstrap/proof.json) records three C generations. The first produced `3bb4c618…`. The last two both produced `6516727aefd31b129cac38075fa6b008ab4adda332ee4798c18383f29f09cfb7`. Check that digest against the uncompressed seed and profile identity, then copy the six files from `$r/training/bootstrap` into `bootstrap/`. Record the parent and three generation hashes, producer and fixed-point note in [seed.json](../../../../bootstrap/seed.json). Replace local path prefixes in the proof with placeholders.

## Qualification

The [qualification run](qualification.json) took 292.3 seconds with a warm native build cache. It used `scripts/qualify.py --since v2026.6-13 --units-pass always --jobs 12` with the published Linux x64 `v2026.6-13` compiler as `--baseline`. We set `CC=clang-23`, used GCC 16.2.1 for native contracts and passed `--timeout 60 --host host/rust/target/release/goose-wasmtime` to each conformance invocation. The working tree includes the version bump and new seed on top of `2298c147`. The report replaces local path prefixes and groups comparison differences by mode and changed fields. It lists every exit change and changed Wasm output.

| Check | Result |
|---|---|
| [Rebuild from the installed seed](bootstrap-default.json) | Passed in 99.2 s with the new profile. Generated C matched the seed and the source hashes matched. |
| Default contracts | 11,783 / 11,783 including 3,961 upstream rows |
| Native with three program units | 6,986 / 6,986 |
| Memory64 | 4,797 / 4,797 |
| Native runtime | 58 / 58 |
| Unit tests | 367 / 367 with no skips |

The portable Wasm64 compiler built the squares example under Wasmtime. Its output ran under Node and printed `sum=140`, matching the native build. The bulk-copy fixture printed `125 5000000` on Linux.

## Output comparison

Of 10,881 compiler invocations per version, 3,103 differed. Compiler stdout always matched. There were no timeouts. All ten exit changes were expected.

| Fixture | Modes | Change |
|---|---|---|
| [Literal zero](../../../../tests/fixtures/spec/literal-zero.goose) | Check, native O0/O2, Wasm O2 | Reject constant division by zero |
| [Nonfixed default](../../../../tests/fixtures/spec/nonfixed-default.goose) | Check, native O0/O2, Wasm O2 | Reject a default value for a variable-size type |
| [External array reference](../../../../tests/fixtures/contracts/slice-pool/extern_array_reference.goose) | Native O0/O2 | Emit C for a grow-only array reference in a foreign call |

The field counts overlap. Diagnostics changed in 343 comparisons. All emitted standalone C files include the updated runtime, so the 2,870 native file differences include every successful emission and the changed exits. Of 11 Wasm file differences, two came from the new rejections and nine from changes to packed layouts, image operations and return copies. The conformance results above check behavior separately from byte equality.
