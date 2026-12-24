# Smaller `-O2` Wasm

Inlined calls left copies, blocks and branches behind. The ten [examples](../../../../examples) and a drawing and H.264 program came to 235,069 bytes before (main at d5f3e528) and 211,449 after, 10.0% less. `wasm-opt -O1` from Binaryen 134 still removes about 14%, down from 21%.

| Program | Before | After |
|---|---:|---:|
| `errors` | 17,372 | 16,779 |
| `functions` | 34,672 | 29,990 |
| `life` | 10,616 | 9,752 |
| `maze` | 12,178 | 11,119 |
| `sieve` | 5,753 | 5,552 |
| `sorting` | 33,841 | 29,127 |
| `squares` | 637 | 621 |
| `sudoku` | 6,030 | 5,593 |
| `tour` | 18,497 | 17,794 |
| `vm` | 13,481 | 12,998 |
| Drawing and H.264 | 81,992 | 72,124 |
| `goosew` itself, Wasm64 | 9,539,733 | 8,863,417 |

## What changed

- An inlined parameter uses the caller's variable when neither changes. A body with a loop keeps its own copies: they end with it, which left `wtime-aot` freer to hold them in registers.
- An inlined body whose exits are all in tail position needs no Wasm block, and its value stays on the stack. `if c { return a; } return b;` becomes an `if` with an `else`.
- An `if` with one condition uses Wasm's `if` in place of two blocks and two branches.
- A variable receives a control expression's result directly, and a loop variable that the body can't change is the counter itself.
- A store's address waits on the stack while its value is computed.
- Unused region marks, a multiplication by one, a `br` to the next instruction and reads of dropped values are gone.

## Time

A cloud VM with four shared cores and other work beside it, so differences of a few percent are noise. Both compilers are development builds made the same way.

- Compiling the examples: unchanged within noise ([examples.json](examples.json), medians of 15).
- Compiling `goosew` to Wasm64: 684 ms before, 640 ms after. `wtime-aot` v0.18.47 then took 693 and 657 ms ([self-build.json](self-build.json), medians of 11 and 7).
- `goosew` built with `wtime-aot`, compiling `examples/functions.goose`: the same.
- Six [LangArena ports](../../../../bench/langarena/ports) (fannkuch, SHA-256, mandelbrot, sieve, merge sort, quicksort) under `wtime-aot` and V8: the best of nine runs is from 10% faster to 5% slower with `wtime-aot`, and from 21% faster to 1% slower in V8.
- **Slower:** the drawing loop in the drawing and H.264 program went from about 0.46 to 0.53 ms a frame with `wtime-aot` v0.18.47. The loop has fewer Wasm instructions, but `wtime-aot` keeps one more of its values in memory. V8 runs the same loop about 10% faster, and `wtime-aot` runs the H.264 half about 3% faster.
