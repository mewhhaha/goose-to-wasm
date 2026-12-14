# Release `v2026.6-4` (Snapshot 93) self-build & reference benchmarks

Low-contention self-build and 8-round reference benchmarks for the verified, Clang-23 PGO-profiled `v2026.6-4` (Snapshot 93) release compiler (`b25f158604b47324...`), consolidating PR #20 (`perf/next-wave`) and PR #21 (`perf/higher-concurrency`).

All builds compile the same pinned `aeb051c4d6aace8fea3663910425b069433c6cba` compiler source tree (`48` files, `82,100` LOC) at `-O2 --wasm-memory64 --wasm-max-pages 4194304` on a quiet AMD Ryzen 7 7800X3D (8 cores / 16 logical CPUs, Linux, `GOOSEW_DAEMON=0`), with pinned tool digests recorded in [`tools.json`](tools.json).

## Building from the same source with upstream Goose

Using the pinned `aeb051c` compiler sources (`front.json`) compared against the separate pinned upstream Goose `v2026.6` + Clang `-O2` reference run (`260.51 s`, `1.80` background CPUs). Both `v2026.6-4` paths use the profiled release `goosew` binary with `--jobs auto` (`16` logical CPUs, dual thread pools, speculative overlap, in-process `wtime-aot` FFI) on a quiet machine (`0.00–0.49` background CPUs):

| Build path | Median (5 runs) | Range | Speedup vs upstream | Output verification |
| --- | ---: | ---: | ---: | --- |
| **Direct Wasm64 (`--jobs auto`)** | **`0.269 s`** | `0.267–0.276 s` | **`967×`** | Rebuilds exact `9,892,635 B` Wasm64 compiler (`27b5d24d...`) |
| **Native Linux x64 via in-process `wtime-aot` (`--jobs auto`)** | **`0.555 s`** | `0.547–0.562 s` | **`470×`** | Rebuilds exact `9,892,635 B` Wasm64 compiler (`27b5d24d...`) |
| Upstream Goose `v2026.6` + Clang (`-O2`, separate ref run) | `260.51 s` | — | `1×` | Reference (`aeb051c`, `1.80` background CPUs) |

> Note: The upstream reference run is the pinned `aeb051c` measurement (`260.508 s`, `1.80` background CPUs), while the `v2026.6-4` trials ran with the profiled release binary at `0.00–0.49` background CPUs (earlier `v2026.6-3` / `frame-dispatch` runs used an unprofiled binary at `2.2–3.1` background CPUs: `0.393 s` / `664×` Direct Wasm64 and `0.838 s` / `311×` native x64).

## Reference runs (80 fresh builds, 8 rounds × 10 modes)

Eight fresh low-contention runs per configuration rebuilding `aeb051c` to the exact **`9,810,934`-byte** Wasm64 module (`7b6e9c100c0cf634...`, [`controls.json`](controls.json)). Portable builds use `--pipeline --outline --bundled-host --worker-arrays --slim` (`4,788,212 B` AOT / `4,788,134 B` V8, `-20.7%` smaller than `v2026.6-3`'s `6.04 MB` image):

| Compiler or engine | Jobs | Median, s | Range, s | User insns, B | Peak RSS, MiB | `worker_join`, ms | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Native `goosew` (PGO) | `1` | **`0.437`** | `0.434–0.472` | `4.35` | `384` | — | `0.08` |
| Native `goosew` (PGO) | `8` | **`0.280`** | `0.278–0.297` | `4.69` | `550` | — | `0.08` |
| **Native `goosew` (PGO)** | **`auto`** | **`0.271`** | `0.267–0.282` | `4.69` | `552` | — | `0.03` |
| V8 (`v26.13.1`, cold) | `3` | **`0.814`** | `0.801–0.831` | `20.17` | `1,162` | `221.1` | `0.00` |
| Regular `wtime-aot` (cold) | `3` | **`0.626`** | `0.619–0.642` | `20.11` | `1,043` | `75.9` | `0.08` |
| FastCompile (cold) | `2` | **`0.570`** | `0.565–0.591` | `15.67` | `875` | `99.0` | `0.32` |
| FastCompile (cold) | `3` | **`0.532`** | `0.530–0.555` | `16.21` | `942` | `56.6` | `0.05` |
| **FastCompile (cold)** | **`auto`** | **`0.493`** | `0.488–0.525` | `16.60` | `1,135` | **`0.0`** | `0.04` |
| Prepared `wtime-aot` (cached) | `3` | **`0.469`** | `0.463–0.472` | `8.40` | `825` | `76.6` | `0.05` |
| **Prepared `wtime-aot` (cached)** | **`auto`** | **`0.421`** | `0.416–0.432` | `8.76` | `1,025` | **`18.7`** | `0.02` |

- With `--jobs auto` (`6` jobs -> `Emit-0` + `4` work-stealing streaming workers finalizing `2,609` functions), FastCompile finishes all optimization and Wasm emission completely behind lifetime checking (`worker_join_ns = 0.0 ms`, lifetime `238 ms`, worker launch `9.6 ms`, engine translation `78 ms`), bringing cold portable Wasm64 self-compilation under half a second (**`0.493 s`**) and cached `wtime-aot` to **`0.421 s`**.
- On the same `4.79 MB` slim portable compiler, FastCompile used **39.7% fewer instructions** than regular `wtime-aot` at startup with `--help` (`7.07 B` vs `11.72 B`, [`startup.json`](startup.json)) and **19.4% fewer** for a full three-job rebuild (`16.21 B` vs `20.11 B`).
