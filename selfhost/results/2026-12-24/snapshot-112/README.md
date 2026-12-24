# Snapshot 112 (`v2026.6-23`)

This release targets Goose `v2026.6`. It checks neighbouring array elements together in Wasm loops, and adds a macOS host with the functions of the Linux one.

## Changes since `v2026.6-22`

- **Neighbouring checks (#73).** At `-O2`, direct Wasm output checks the accesses `a[i * 4]` to `a[i * 4 + 3]` in one loop step with a single comparison. If it fails, the separate checks run and report the same error as before.
- **macOS host (#74).** `host/macos/arm64.goose` offers the `linux.goose` functions on Apple silicon and translates errors, addresses, flags and options. It needs `wtime-aot` v0.18.44 for `--backend aarch64-macos --host`. The new `hosts` job links one program on Linux and runs it on x64 Linux, arm64 Linux and macOS 15.

## Bootstrap

Start from [Snapshot 111](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-22/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release112
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir "$r/default"
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `bb1f1df4763562d2700d2c66e094670b6f7cb036a1e5fb9cc639c74e6191aab5`. The profile's SHA-256 is `805cf56a7dade3906e4a8e08def7ce26ad6ecebcbc32c3bfbb9232cdd3c49102`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `117fc39ab44682baaefb73e6b63bf8c4932a8dbae4dc5f202d1dd2819c6b20ad`).

## Drawing and encoding a picture

[This program](draw_scene_bench.goose) draws a 960 by 540 BGRA picture with [goose-webrtc's `scene.goose`](https://github.com/mewhhaha/goose-webrtc/blob/42c56ee/src/scene.goose) and encodes it with [goose-h264](https://github.com/mewhhaha/goose-h264/tree/62ec802fdcef12dcaf8ee6d821a4c6da3230056a). It was compiled with `--target wasm-direct --wasm-max-pages 2048 -O2`. Times per frame are the median of 20 alternating runs of 300 frames on a four-core cloud machine. Both `wtime-aot` versions are the published Linux builds. [Raw data](draw-scene.json), in the order draw, encode

| `goosew` | `wtime-aot` | Draw | Encode |
|---|---|---|---|
| `v2026.6-22` | v0.18.43 | 1,019 µs | 908 µs |
| `v2026.6-23` | v0.18.43 | 866 µs | 910 µs |
| `v2026.6-22` | v0.18.44 | 680 µs | 804 µs |
| `v2026.6-23` | v0.18.44 | 378 µs | 812 µs |

## Comparison with the published `v2026.6-22` Linux build

Same machine, `-O2`, medians of 15 alternating runs. Times include process start. All ten Wasm files are byte-identical, so their run times were not measured. [Raw data](examples.json)

| Example | Wasm bytes | Compile ms |
|---|---|---|
| `errors` | 17,372 | 6.5 → 6.5 |
| `functions` | 34,672 | 9.5 → 9.6 |
| `life` | 10,616 | 5.5 → 5.4 |
| `maze` | 12,178 | 6.6 → 6.4 |
| `sieve` | 5,753 | 5.4 → 5.5 |
| `sorting` | 33,841 | 9.1 → 9.0 |
| `squares` | 637 | 3.5 → 3.4 |
| `sudoku` | 6,030 | 5.4 → 5.4 |
| `tour` | 18,497 | 6.7 → 5.9 |
| `vm` | 13,563 | 5.9 → 5.3 |

Compile times are the same within noise.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime and `wtime-aot` built from the v0.18.44 commit `a0c15492`.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 398 run, 12 skipped, none failed |
| Output compared with `v2026.6-22` | 10,885 builds, none differ |

None of the compared programs has a loop that the new check applies to. `tests/test_neighbour_checks.py` covers it, and about 23,000 random programs with such loops behaved the same with and without the change.

`tests/test_linux_host.py` and `tests/test_portable_host.py` pass on x64 with this release's `goosew` and the published wtime v0.18.44. The `hosts` job runs the second on macOS 15, arm64 Linux and x64 Linux. Its x64 program is now linked for `x86-64-v3`. It used to be linked for the processor of the linking machine and failed when a later job got an older one.
