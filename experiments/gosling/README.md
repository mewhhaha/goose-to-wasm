# gosling: goose-to-wasm from scratch, as an experiment

Can goose-to-wasm be rebuilt with less code, steadier performance and faster
compiles? gosling is about 6,000 lines of Goose that compile Goose to Wasm
(memory64). It compiles all programs in `examples/`, itself, the whole of
`selfhost/`, and all 263 programs of twelve other Goose projects.
The goosew that it makes compiles its own source to the same bytes as the
release does.

It is an experiment. It checks no lifetimes and is not used by anything.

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
  has fewer than 60 bytes of body, or takes a block and has fewer than 1,000.
  There are no budgets, so a call costs the same everywhere. Generics, blocks
  and inlining are all the same thing: the body is lowered again in place. A
  larger function is made once for each block that it gets.
- **A growable array never moves and has no owner to look up.** Each has its own
  room in the address space, so its start is a constant or a fixed offset, and
  only its length is loaded. `link` divides the memory by the number of arrays
  that can be alive at once (`--stats` prints the result). With 64-bit
  addresses to spare that is 256 MiB to 1 GiB for each.
- **No work repeats per nesting level.** What is known is kept in logs and
  taken back where branches meet.

Rare forms pay for themselves. Calls are followed by a check for `return from`
only where one can pass through them. A variable that turns out to need an
address makes its function start again, instead of a pass that looks ahead.

## Results

Linux x64, 4 cores, 2026-12-31, against goosew v2026.6-35 and wtime v0.18.59.
Medians of 5 runs (3 for the projects), one job unless stated.

Compiling `selfhost/main.goose` (102,000 lines):

| Compiler | Built by | Time | Memory |
|---|---|---:|---:|
| goosew, released | Clang with profile | 1,015 ms | 381 MB |
| goosew, released, 4 jobs | Clang with profile | 447 ms | 767 MB |
| goosew | goosew + wtime-aot | 1,716 ms | 311 MB |
| goosew | gosling + wtime-aot | 1,621 ms | 319 MB |
| gosling | goosew + wtime-aot | 868 ms | 38 MB |
| gosling | gosling + wtime-aot | 774 ms | 37 MB |

About a quarter of goosew's time are lifetime checks, which gosling does not
have. The module is 6.87 MB instead of 8.53 MB.

Compiling other projects, with gosling built by goosew:

| Program | goosew | goosew, 4 jobs | gosling | Module, goosew | Module, gosling |
|---|---:|---:|---:|---:|---:|
| goose-surf's `ks_engine` | 5,884 ms | 25,006 ms | 1,040 ms | 7.56 MB | 5.89 MB |
| goose-tools | 928 ms | 570 ms | 435 ms | 7.78 MB | 3.25 MB |
| pen's player | 927 ms | 660 ms | 282 ms | 4.35 MB | 2.80 MB |
| scriptw | 880 ms | 428 ms | 570 ms | 11.92 MB | 5.41 MB |

With more than one job goosew needs 25 seconds for `ks_engine`, for the same bytes.

- **Projects**: goose-codecs, goose-crypto, goose-formal, goose-https,
  goose-linux, goose-sqlite, goose-surf, goose-tools, pen, scriptw, squid-lang
  and wtime were built with gosling and ran their own tests, dd its command line
  tests. The results are those of goosew's builds, with one exception:
  pen's autosave of a 6 MiB state in the browser stops with "array is full",
  because each array gets 19 MB there and it needs more. scriptw was built for
  64-bit memory for this, and goose-surf's Wasm for web pages stayed with goosew.
- **Run time**: 12 benchmarks of this repository take 0.97 to 1.11 times as long
  as with goosew, 1.02 on average. The 22 of goose-crypto take 0.91 to 1.24
  times as long, 1.06 on average.
- **Steady compile time**: made-up programs of 10,000 to 84,000 lines take 3.7
  to 4.2 µs a line (goosew: 4.5 to 4.9). A single function of 2,000 to 32,000
  lines takes 6.0 to 9.0 µs a line (goosew: 10.2 to 21.9).
- **Conformance**: of 2,520 programs, 1,983 are right, 246 refused, 242 print
  something wrong and 49 fail in another way (`check.py`).
- **The price of more language**: the first version had 4,300 lines, got 1,238
  of these programs right, and compiled `selfhost/` about 15% faster.

## What is missing

- All lifetime checks, and most error messages. Wrong programs can compile.
- Only memory64. The room of each growable array is fixed when the program is
  linked, so a program with little memory and many arrays has little for each.
- Coroutines, arrays of arrays that own their memory in structs, some forms of
  constructors that name their parts, `return from` a function inside another
  one, overflow checks of `--debug`.
- 242 programs compile and behave differently. Among the causes looked at are
  overloads chosen by literals or optional values, custom print functions for
  slices and numbers, pools chosen by a `match`, checks of bound index types,
  rounding of some `f32` literals, and quirks of goosew that the tests record.
- It runs on one thread. Functions share no results after the declarations, so
  several should be possible, but that has not been tried.

## Use

    goosew experiments/gosling/main.goose --target aot-x64 --wasm-memory64 --wasm-stack-reserve 256M -O2 -o gosling
    ./gosling --allow-files / -- $PWD/examples/tour.goose --stdlib $PWD/stdlib -o tour.wasm --stats
    wtime-aot --backend x64 tour.wasm -o tour
    python3 experiments/gosling/check.py ./gosling

`--dump NAME` prints the operations of a function.
