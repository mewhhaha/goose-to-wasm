# Direct Wasm multi-memory experiment

The rewriter takes a Direct Wasm module compiled with equal regions and `--wasm-region-stats`. It keeps each logical region address stable and gives each payload a separately growing WebAssembly memory. Memory 0 holds static data and activation frames. One auxiliary memory holds the region footers and a 64 KiB buffer for copies between memories. `--pages` caps the sum of all grown pages per instance, including memory 0 and the auxiliary memory. Released regions can reuse their pages. The prototype retains those pages until the instance exits.

Use a large **virtual** `--wasm-max-pages` so that region boundaries leave enough space for asymmetric payloads. The rewrite sets the separate physical budget. This example uses a virtual 1 GiB layout and caps actual grown pages at 16 MiB. It requires WABT 1.0.42, Python 3, and an engine that supports multi-memory.

```sh
build/bin/goosew examples/sorting.goose --stdlib stdlib --target wasm-direct \
  -O2 --wasm-region-stats --wasm-max-pages 16384 -o build/sorting-virtual.wasm
python3 experiments/wasm-multi-memory/rewrite.py \
  build/sorting-virtual.wasm build/sorting-multi.wasm --pages 256
node scripts/run_wasm.mjs build/sorting-multi.wasm
.venv/bin/python scripts/run_wasmtime.py build/sorting-multi.wasm
```

The prototype intercepts scalar, SIMD and bulk memory accesses in emitted Wasm. It checks full ranges and uses native `memory.copy` for overlapping copies within a memory. Cross-memory copies stream through the auxiliary buffer. Host imports use `goose.memory_locate` to translate the same logical addresses in the Node and Python Wasmtime runners. Node thread workers still instantiate private sets of memories, and the budget applies to each worker. The Python runner covers single-instance programs. The Rust, browser and wtime hosts have no support for this experimental ABI.

The large fixed layout is an input to the rewriter. The measured branch uses one memory per region, so Wasmtime 50.0.1 rejects the self-hosted compiler's 951 memories at validation. V8 ran the same module. Results and known limits are in the [comparison report](../../bench/results/2026-12-10/wasm-memory-layouts/README.md).
