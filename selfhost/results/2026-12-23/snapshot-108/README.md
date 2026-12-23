# Snapshot 108 (`v2026.6-19`)

This release targets Goose `v2026.6`. Direct Wasm output is smaller, and some programs run faster.

## Changes since `v2026.6-18`

- **One memory by default (#57).** Pooled data stacks each get a range of `memory 0`, so loads and stores no longer pick a memory at run time. If one memory can't give every stack enough room, the compiler uses separate memories as before.
- **Unused code removed (#57).** At `-O1` and above, functions and static tables that nothing uses after inlining are left out.
- **Bulk copies and fills (#57).** At `-O2`, index loops that copy an array or repeat a byte use `memory.copy` and `memory.fill`.
- **Fixed:** at `-O2`, a loop could read an array's old length after the array changed in a later result of an inlined `return`, in a later initializer of a declaration, or before a `defer` ran (#58).
- **Fixed:** `wtime-aot` programs that read more than 4,096 bytes of input got corrupted data in `v2026.6-18` (#57).
- **Fixed:** `--wasm-outline` could write an invalid module (#57).

## When to use `--portable`

The one memory has to reach the last stack in use, so it reports a larger size even though the gaps are untouched. Build with `--portable` if your host caps memory size or copies memory to grow it. That option keeps separate memories. Phones and hosts with memory caps were not tested.

## Bootstrap

Start from [Snapshot 107](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-18/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release108
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `dce96ee7f55cb7718bc389a437b19469a5713da1cbe5a742587069a55ae90188`. The profile's SHA-256 is `edc33b2e8785385e1d5050277ce7e73ad1c1f30d445947491bd43a72a8e27160`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `8842fd6991948d02036ddb5554cd7853f4890f2181ed471a30a203c1d47466ab`).

## Comparison with the published `v2026.6-18` Linux build

Four-core cloud machine, `-O2`, medians of 15 alternating runs, `wtime-aot` v0.18.39. Times include process start. [Raw data](examples.json)

| Example | Wasm bytes | `wtime-aot` executable bytes | Compile ms | Ahead-of-time run ms |
|---|---|---|---|---|
| `errors` | 39,645 → 17,372 | 103,111 → 53,087 | 12.5 → 12.6 | 1.1 → 0.9 |
| `functions` | 97,018 → 34,672 | 205,350 → 86,744 | 25.4 → 17.1 | 1.1 → 1.1 |
| `life` | 28,631 → 10,616 | 74,131 → 40,867 | 10.0 → 10.4 | 36.3 → 12.7 |
| `maze` | 44,781 → 12,178 | 103,100 → 40,196 | 13.4 → 12.4 | 1.1 → 0.9 |
| `sieve` | 20,555 → 5,977 | 57,749 → 30,399 | 11.4 → 11.3 | 2.4 → 1.6 |
| `sorting` | 100,470 → 33,841 | 217,589 → 78,651 | 23.0 → 13.6 | 189.4 → 110.8 |
| `squares` | 712 → 637 | 21,425 → 21,425 | 5.1 → 5.0 | 0.7 → 0.7 |
| `sudoku` | 23,594 → 6,591 | 57,851 → 31,710 | 9.6 → 8.9 | 12.1 → 11.7 |
| `tour` | 24,219 → 18,682 | 75,359 → 52,504 | 10.2 → 9.2 | 1.0 → 1.0 |
| `vm` | 32,512 → 13,734 | 78,268 → 40,702 | 9.3 → 9.1 | 0.9 → 0.9 |

By geometric mean, Wasm is 2.45× smaller, executables are 1.88× smaller and compiles take 1.13× less time.

Large programs barely change. The frozen 82,100-line compiler `aeb051c4` built in 429.8 ms against 427.4 ms (medians of 20), and its Wasm64 module went from 8,600,740 to 8,316,531 bytes. In Node 22.24.0, four small examples changed by −0.8 to +4.4 ms on runs of about 50 ms (medians of 40 pairs), so start-up there may be slightly slower.

## Qualification

| Check | Result |
|---|---|
| Direct Wasm32 conformance, `-O0` and `-O2`, Wasmtime | 4,797 / 4,797 passed |
| Direct Wasm64 conformance, `-O0` and `-O2`, Wasmtime | 4,797 / 4,797 passed |
| Unit test files, Node 24.24.0 for the threaded ones | 53 of 57 passed |

`test_aot_wasmtime`, `test_native_wasmtime` and `test_runtime_session` need the C Wasmtime host, and `test_compiler_comparison_charts` needs matplotlib. They were not run here. Native conformance runs in the pull request's qualification job.
