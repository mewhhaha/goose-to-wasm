# Fixed-width binary reads, 18 December 2026

The shared 32- and 64-bit readers now take a slice beginning at the
requested offset and assert that enough bytes remain. Goose can prove
the constant byte indices in each expression. In the native build,
Clang combined the bytes into one unaligned load and used `bswap` for
big-endian words on x64. Both standard libraries use the same Goose
source. The vendored manifest retains the upstream digest of
`binary.goose` alongside the digest of the local version.

For untrusted offsets, use the `read_*` functions. They still return
a zero value and `false` on failure and leave a reader's position
unchanged. The low-level readers assume a valid offset. If the word
extends past the end of the slice, they now report an assertion
failure. A truncated 32-bit read trapped at the caller's line on
native, wasm32 and memory64 at both `-O0` and `-O2`.

## Isolated reads

[words.goose](words.goose) reads 33,554,432 words per process. A stride
of 13 visits every offset in a 64 KiB window, including each possible
alignment. The input has eight extra bytes. The two builds returned
identical sums for every run. The separate unaligned data test in
[the library tests](../../../../tests/test_upstream_fixes.py) checks
byte order directly, including the high bit and the last valid offset.

Median CPU milliseconds for the previous library and the new one appear
in each cell. Compare within columns. The native measurement includes
process startup. Wasmtime measures the thread running `_start` after
compilation and instantiation.

| Reader | Clang x64 | Wasmtime, wasm32 | Wasmtime, memory64 |
|---|---:|---:|---:|
| `u32le` | 48.452 → 18.657 | 122.93 → 78.55 | 134.53 → 127.74 |
| `u32be` | 50.842 → 27.659 | 118.12 → 80.14 | 132.58 → 129.14 |
| `u64le` | 93.153 → 27.441 | 224.73 → 127.27 | 267.18 → 224.51 |
| `u64be` | 92.510 → 26.601 | 228.99 → 130.19 | 251.70 → 230.60 |

Ten paired native rounds and six paired Wasm rounds alternated build
order on a single logical CPU per comparison under shared load. All
native comparisons favored the new readers. The smallest measured
change, 2.6% for memory64 `u32be`, won four of six rounds.

Both libraries used the same compiler from
[e489c09](https://github.com/mewhhaha/goose-to-wasm/commit/e489c09ee32cbef33b1b18f340d7e82e0fa13911)
on Linux x64, AMD Ryzen 7 7800X3D, Clang 23.1.5 and Wasmtime 50.0.1
with Cranelift speed optimization. The compiler executable SHA-256
was `27015a8ec23495b4b2258e22eb0d5f40ed0e4fe493124fb76994c154ae464a90`.
The previous library is the `stdlib` directory at that commit.

From the repository root, set `LIB` to each library directory and
`GOOSEW` to the compiler. To run one case, use the commands below.
Replace `u32le` with any reader in the table. Add `--wasm-memory64`
to the direct Wasm command for the wide version.

```sh
SRC=bench/results/2026-12-18/binary-words/words.goose
mkdir -p build/words
"$GOOSEW" "$SRC" --stdlib "$LIB" --target c -O2 -o build/words/read.c
clang -O2 -Wno-parentheses-equality build/words/read.c -lm -pthread -o build/words/read
build/words/read u32le
"$GOOSEW" "$SRC" --stdlib "$LIB" --target wasm-direct -O2 -o build/words/read.wasm
.venv/bin/python scripts/run_wasmtime.py build/words/read.wasm -- u32le
```

## Squid rolling workload

A frozen [wtime 2fb153c8](https://github.com/mewhhaha/wtime/commit/2fb153c8f3be6bfbcca48c32e7d888a0ef104b3a)
snapshot ran [Squid 511b568d](https://github.com/mewhhaha/squid-lang/commit/511b568dc7b1654bbfa6928804ef185671029717)
with the same compiler and Clang flags. For the shared builds, both
sparse read sites in `src/runtime/fast.goose` used `binary::u32le`
instead of the local `fast_page_u32le`. The third build kept the
local helper and used the new library for all other reads. The register
interpreter used its four-entry page cache in all three builds.

Six rounds covered all build orders on one logical CPU. Median user
plus system CPU time for the CLI and children fell from 3.2815 s to
2.9975 s (8.7%) when changing the shared library. The local helper
build took 2.8055 s. These results support keeping the local helper
in wtime for now. A first comparison with a different library version
for the local helper build gave similar medians of 3.2845 s, 3.0015 s
and 2.8240 s respectively. All replies matched byte for byte at 4,096
and 65,536 elements. The shared build passed seven host checks and all
567 standard library and language tests.

```sh
squid test --goose --jobs 1 tests/lang/batch_a/reductions_ownership_execution.sq --json
```

## Alternatives measured

- Taking an exact-width slice before assembling the word helped native
  loads. On memory64, the Wasm code still extracted the slice length
  for each byte. That version took 9–11% longer for 32-bit words and
  45–48% longer for 16-bit words. A length assertion on the remaining
  slice eliminated the per-byte checks. The two-byte readers keep their
  original implementation because even the explicit length branch
  slowed them down on memory64.
- Without `inline`, the shared helper still compiled to one native word
  load, but calls remained inside the grouped loop. In an earlier
  four-round comparison the inline version took 2.8065 s versus 2.9560 s.
- A branch with an explicit `abort` for a short input increased the
  size of the surrounding load helper enough for Clang to leave it
  out of line. It took 3.419 s against 3.293 s for the previous shared
  library in that comparison. The assertion keeps the same range
  requirement with a smaller failure path.

## Qualification

The bootstrap reached a fixed point. The compiler output comparison
used the candidate library with both compilers and found zero differences
across 10,730 outputs. The default conformance suite passed 11,717 of
11,719 rows and memory64 passed 4,773 of 4,779. Both failure sets
matched their recorded gaps exactly. All 54 native checks passed.
The unit suite passed 263 tests and skipped 20 with Node 26.13.1.
