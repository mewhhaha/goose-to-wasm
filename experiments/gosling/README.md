# gosling: goose-to-wasm from scratch, as an experiment

Can goose-to-wasm be rebuilt with less code, steadier performance and faster
compiles? gosling is a working answer for part of the language: about 4,300
lines of Goose that compile Goose to Wasm (memory64). It compiles all programs
in `examples/`, itself, and the whole of `selfhost/`. The goosew that it makes
compiles its own source to the same bytes as the release does.

It is an experiment. It checks no lifetimes, knows only part of the language
(see below) and is not used by anything.

## How it works

One function is the unit of work, from its text to its bytes.

1. **Declarations** (`lexer`, `syntax`): signatures, structs and globals are
   parsed. Bodies are skipped by counting braces, except short ones.
2. **One function at a time**, starting at `main`, each once it is called:
   - `syntax` parses its body and notes which names are assigned, which need an
     address and what is called, so nothing has to walk the tree for that.
   - `lower`, `expr` and `call` go over the tree once. They find the types and
     make a flat list of operations at the same time. `ir` folds constants,
     reuses equal values, forwards loads and stores, and drops checks that
     earlier ones cover, while each operation is made. There is no pass that
     looks for patterns later.
   - `emit` goes over the list three times: what is used (from the back), what
     stays on Wasm's stack (from the back), bytes (from the front).
   - The tree and the list are dropped again. Memory does not grow with the
     program's bodies.
3. **Link** (`link`): the bodies are put together and calls get their numbers.

Three choices keep the cost predictable:

- **Inlining follows one rule** on the function's own text: marked `inline`,
  takes a block, returns without a type, or has fewer than 60 bytes of body.
  There are no budgets, so a call costs the same everywhere. Generics, blocks
  and inlining are all the same thing: the body is lowered again in place.
- **A growable array never moves and has no owner to look up.** Each has its own
  256 MiB of address space, so its start is a constant or a fixed offset, and
  only its length is loaded.
- **No work repeats per nesting level.** What is known is kept in logs and
  taken back where branches meet.

## Results

Linux x64, 4 cores, 2026-12-31, against goosew v2026.6-35 and wtime v0.18.59.
Medians of 7 runs, one job unless stated.

Compiling `selfhost/main.goose` (102,000 lines):

| Compiler | Built by | Time | Memory |
|---|---|---:|---:|
| goosew, released | Clang with profile | 1,051 ms | 382 MB |
| goosew, released, 4 jobs | Clang with profile | 470 ms | 762 MB |
| goosew | goosew + wtime-aot | 1,726 ms | 311 MB |
| goosew | gosling + wtime-aot | 1,638 ms | 318 MB |
| gosling | goosew + wtime-aot | 756 ms | 36 MB |
| gosling | gosling + wtime-aot | 587 ms | 36 MB |
| gosling | Clang | 470 ms | 37 MB |

About 255 ms of goosew's 1,051 ms are lifetime checks, which gosling does not
have. The module is 6.84 MB instead of 8.53 MB.

- **Run time** (best of 3 runs): 12 benchmarks of this repository take 0.94 to 1.17 times as long
  as with goosew, 1.04 on average. Fibonacci, merge sort and the sieve are 13 to
  17% slower. gosling itself runs 22% faster when gosling compiles it.
- **Steady compile time**: made-up programs of 10,000 to 84,000 lines take 2.6
  to 2.8 µs a line (goosew: 4.2 to 4.8). A single function of 2,000 to 32,000
  lines takes 4.9 to 7.3 µs a line (goosew: 9.6 to 20.5).
- **Conformance**: of 2,520 programs, 1,238 are right, 1,041 refused, 188 print
  something wrong and 53 fail in another way (`check.py`).

## What is missing

- All lifetime checks, and most error messages. Wrong programs can compile.
- Relative references (`T&<u32>`), pools and `reusable`, coroutines, threads,
  `const for` and `const assert`, linear types, elements of varying size,
  arrays with small length types or a limit from run time, dispatch over enum
  variants, `return from` through a real call, overflow checks of `--debug`.
- 188 programs compile and behave differently. The causes looked at are the
  order in which an argument is read and changed, own print functions for
  structs, lengths of varints, and what a failed construction leaves behind.
- Only memory64. A program can have about 16,000 growable arrays alive in 4 TiB.
- It runs on one thread. Functions share no results after the declarations, so
  several should be possible, but that has not been tried.

## Use

    goosew experiments/gosling/main.goose --target aot-x64 --wasm-memory64 --wasm-stack-reserve 256M -O2 -o gosling
    ./gosling --allow-files / -- $PWD/examples/tour.goose --stdlib $PWD/stdlib -o tour.wasm --stats
    wtime-aot --backend x64 tour.wasm -o tour
    python3 experiments/gosling/check.py ./gosling

`--dump NAME` prints the operations of a function.
