# Snapshot 110 (`v2026.6-21`)

This release targets Goose `v2026.6`. It fixes wrong Wasm for deferred loops and for the defaults of pooled elements, and a compiler overflow.

## Changes since `v2026.6-20`

- **Deferred loops (#64).** Each exit emits its own copy of a deferred body. Every copy now gets its own Wasm locals.
- **Pooled element defaults (#65).** Dead code removal follows the element default of `alloc_slice` and `realloc_slice`. Before, functions and tables that only such a default used were dropped.
- **Match patterns (#65).** A variant in a match pattern no longer keeps a node index where the lifetime checker expects a symbol. A collision between the two gave recursive functions endless concrete frames.

## Bootstrap

Start from [Snapshot 109](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-20/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release110
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names. The archive keeps its profile runtime under `x86_64-unknown-linux-gnu`, so a symbolic link gave it the other name too.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `0f9102eaf8a5ffcf31f974e07b5d089d7817c9ff3b6c741f4484372107aa124b`. The profile's SHA-256 is `cf023b8508db7f46110bc08c26ccdd3ac542aa47ba5cb8f69eae43787a21efb2`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `16f74e66ff3f04dded4260f5d482ee954b60c5ef03239a9e30d23f3547ee7ca0`).

## Comparison with the published `v2026.6-20` Linux build

Four-core cloud machine, `-O2`, medians of 15 alternating runs. Times include process start. All ten Wasm files are byte-identical, so their run times were not measured. [Raw data](examples.json)

| Example | Wasm bytes | Compile ms |
|---|---|---|
| `errors` | 17,372 | 9.1 → 9.1 |
| `functions` | 34,672 | 14.5 → 13.8 |
| `life` | 10,616 | 7.7 → 7.5 |
| `maze` | 12,178 | 9.1 → 8.9 |
| `sieve` | 5,753 | 7.8 → 7.5 |
| `sorting` | 33,841 | 11.4 → 12.1 |
| `squares` | 637 | 4.6 → 4.4 |
| `sudoku` | 6,030 | 7.8 → 7.9 |
| `tour` | 18,497 | 8.0 → 7.8 |
| `vm` | 13,563 | 7.8 → 7.6 |

Compile times are the same within noise.

## Qualification

`scripts/qualify.py` ran on `c101a9ff`, which differs from the release's compiler sources only in the version string. It used Node 24 and Wasmtime.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 391 run, no failures, 16 skipped |
| Output compared with `f7ec4454` (after #64) | 16 of 10,885 builds differ, all Wasm at `-O2`: 15 drop functions that nothing calls, and one that failed to compile now compiles (#65) |
