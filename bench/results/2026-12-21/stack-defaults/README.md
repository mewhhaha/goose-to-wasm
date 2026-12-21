# Data stack defaults on the integrated compiler

Direct Wasm uses pooled memories. Wasm64 AOT uses sparse stacks.
[Selection and compatibility](../../../../docs/GUIDE.md#choosing-wasm-data-stacks)

The earlier [pool](../wasm-multi-memory-pool/README.md) and
[sparse](../wasm-sparse-stacks/README.md) experiments measured separate
branches. This comparison uses the same compiler and source for each layout.

| Layout | Wasm bytes | Emit ms, three runs | Median ms | V8 check | Wasmtime check |
| --- | ---: | --- | ---: | --- | --- |
| Fixed | 11,252,832 | 1159.82, 1098.55, 946.24 | 1098.55 | exhausted | exhausted |
| Portable | 9,778,867 | 1186.07, 1140.20, 759.93 | 1140.20 | pass | pass |
| Sparse | 10,396,773 | 1128.82, 1169.17, 1111.02 | 1128.82 | omitted | pass |

The portable module shrank 13.1% and completed both checks without a profile.
Sparse stacks can raise the declared maximum beyond V8's 16 GiB limit.
The fixed layout failed with `data region exhausted` on both hosts.
A single loaded-host run took 12.70 s wall on V8 for portable and
17.77 s and 16.12 s wall on Wasmtime for portable and sparse respectively,
including compilation. Host load varied substantially. These timings do
not establish an emission or execution speedup.

## Reproduction

Build with `python scripts/bootstrap.py --verify --jobs 10 --build-dir build/dev2`.
Run the following with no layout flag, with `--wasm-fixed-regions` and with
`--wasm-sparse-stacks`. For emission timings start with fixed, portable,
sparse and rotate the first item to the end after each round. Each module
matched the corresponding automatic job count build byte for byte.

```sh
build/dev2/bin/goosew selfhost/main.goose --stdlib stdlib --no-daemon \
  --target wasm-direct -O2 --wasm-memory64 --wasm-max-pages 262144 -j 1 -o build/check.wasm
host/rust/target/release/goose-wasmtime build/check.wasm --no-cache -- selfhost/main.goose --stdlib stdlib --check
node scripts/run_wasm.mjs build/check.wasm -- selfhost/main.goose --stdlib stdlib --check
```

- Git trees for selfhost and stdlib were `b6a69db102e0af5cdfe3be28a76b04d4068121df` and `5e7649c6b4fb9014153902dff5c038ba916d9eec`.
- Compiler SHA-256 `f1b8f5f48cd5d147a3d0409dbdb8783c35081b034201509b152b334e1c90e485`.
- Node 26.15.1 SHA-256 `6ed25b3b5f44fc7cc4802bd4e71535b0a55a0b693f4d60c7f134b0ee06042a33`.
- Rust Wasmtime 50.0.1 host SHA-256 `f1bee912ebbd271c291590097463328dd5510c28c2bb9df4061d261f7ed77198`.
- Conformance manifest SHA-256 `6b80622318659cc96f6b6adc4a586d18d40039e6abbb8cec9b6fbd57e861872e`.
  Default contracts passed 11,783/11,783 and Wasm64 passed 4,797/4,797.
  Parallel runs timed out on combined varint length cases. Default retries
  passed and the full Wasm64 rerun with three jobs passed without retries.
- All 389 qualification unit tests passed across 33 modules, including
  three prerequisite-dependent tests rerun separately. Native runtime
  checks passed all 58 steps. Sieve ran on x64 in both modes. AArch64 was
  cross-compiled only. Wasm64 AOT defaults matched explicit sparse output
  byte for byte on both architectures.
