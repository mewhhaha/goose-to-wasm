# gosling: goose-to-wasm from scratch, as an experiment

Can goose-to-wasm be rebuilt with less code, steadier performance and faster
compiles? gosling is about 6,900 lines of Goose that compile Goose to Wasm
(memory64). It compiles all programs in `examples/`, itself, the whole of
`selfhost/`, and all 263 programs of twelve other Goose projects.
The goosew that it makes compiles its own source to the same bytes as the
release does.

It is an experiment and is not used by anything.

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
3. **Lifetimes** (`trace`, `life`): while a function is made, it leaves a short
   list of what matters for its references: where each comes from, where it is
   used, which arrays get shorter and which variables end. Once all functions
   are known, `life` goes through the lists, callees first, and writes a summary
   of each function for its callers. Functions that call each other are repeated
   until their summaries stay the same. No text or tree is read again. A summary that
   would need more than 64 places only tells of the parameters themselves and of
   arrays that get shorter, so large groups of functions stay cheap.
4. **Link** (`link`): the bodies are put together and calls get their numbers.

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
  addresses to spare that is 256 MiB to 1 GiB for each. If a program's memory is
  limited, to between 4 and 64 GiB, arrays of bytes get half as much as the others:
  most of them hold short texts.
- **No work repeats per nesting level.** What is known is kept in logs and
  taken back where branches meet.

Rare forms pay for themselves. Calls are followed by a check for `return from`
only where one can pass through them. A variable that turns out to need an
address makes its function start again, instead of a pass that looks ahead.

## Results

Linux x64, 4 cores, 2027-01-01, against goosew v2026.6-36 and wtime v0.18.59.
Medians of 5 runs (3 for the projects), one job unless stated.

Compiling `selfhost/main.goose` (102,000 lines):

| Compiler | Built by | Time | Memory |
|---|---|---:|---:|
| goosew, released | Clang with profile | 1,069 ms | 382 MB |
| goosew, released, 4 jobs | Clang with profile | 445 ms | 776 MB |
| goosew | goosew + wtime-aot | 1,691 ms | 314 MB |
| goosew | gosling + wtime-aot | 1,610 ms | 319 MB |
| gosling | goosew + wtime-aot | 1,291 ms | 72 MB |
| gosling | gosling + wtime-aot | 1,072 ms | 72 MB |

The lifetime checks take 260 ms of the last line, and noting down what they need
about 40 ms more. Without them it was 774 ms and 37 MB.

Compiling other projects, with gosling built by goosew:

| Program | goosew | goosew, 4 jobs | gosling | Module, goosew | Module, gosling |
|---|---:|---:|---:|---:|---:|
| goose-surf's `ks_engine` | 3,570 ms | 2,774 ms | 1,489 ms | 9.03 MB | 5.89 MB |
| goose-tools | 976 ms | 625 ms | 688 ms | 7.78 MB | 3.25 MB |
| pen's player | 975 ms | 683 ms | 473 ms | 4.35 MB | 2.80 MB |
| scriptw | 884 ms | 398 ms | 658 ms | 11.92 MB | 5.41 MB |

squid-lang's compiler takes longest, 4.4 s: 190 of its functions call each other,
so their lifetimes are gone through several times.

- **Projects**: goose-codecs, goose-crypto, goose-formal, goose-https,
  goose-linux, goose-sqlite, goose-surf, goose-tools, pen, scriptw, squid-lang
  and wtime were built with gosling and ran their own tests, dd its command line
  tests. The results are those of goosew's builds. goose-formal's own tests need
  the prover Bend, so only its programs were compiled.
  scriptw was built for 64-bit memory for this, and goose-surf's Wasm for web
  pages stayed with goosew.
- **Run time**: 12 benchmarks of this repository take 0.96 to 1.10 times as long
  as with goosew, 1.03 on average. The 22 of goose-crypto take 0.92 to 1.24
  times as long, 1.05 on average.
- **Steady compile time**: made-up programs of 10,000 to 84,000 lines take 4.1
  to 4.7 µs a line (goosew: 5.0 to 5.4). A single function of 2,000 to 32,000
  lines takes 6.3 to 9.1 µs a line (goosew: 10.4 to 21.1).
- **Conformance**: of 2,520 programs, 2,054 are right, 244 refused, 173 print
  something wrong and 49 fail in another way (`check.py`).
- **Lifetimes**: of the 485 test programs that goosew refuses because an array
  that gets shorter still has references, gosling refuses 442, and 98 of the 159
  that store a reference where it outlives its target. It wrongly refuses 2 of
  the 134 that have to be accepted, and none of the 263 programs of other projects.
  Of 2,941 random programs it refused none that goosew accepts, and about 85% of
  those that really reach an element that is gone.
- **The price of more language**: the first version had 4,300 lines, got 1,238
  of these programs right, and compiled `selfhost/` about 15% faster.

## What is missing

- Some lifetime checks, and most error messages. Not seen are what a function
  with a shortened summary keeps or uses behind its parameters, arrays that inner
  functions capture which call themselves, and two parameters that share what
  they keep after a store. `T[..]` counts as `T[>..]`, so a few correct programs
  are refused.
- Only memory64. The room of each growable array is fixed when the program is
  linked, so a program with little memory and many arrays has little for each.
- Coroutines, arrays of arrays that own their memory in structs, some forms of
  constructors that name their parts, `return from` a function inside another
  one, overflow checks of `--debug`.
- 97 test programs compile and print something else. The causes:
  - The value of an array is read at another moment than in goosew, when the same
    expression changes it or stops halfway (31).
  - A function that returns `u8[u8]` with more elements than the length can count
    stops with "array is full" instead of wrapping (18).
  - The numbers that pools give out, and when they give memory back (11).
  - `let` globals that are written through a reference (6), distances of 32 bits
    between separate growable arrays (5), details of custom print functions (5),
    and overloads chosen by `const` (3).
  - Expected outputs that hold leftovers of cancelled results (4), and 14 rare ones.

  76 more print something else on this machine with goosew and wtime-aot too,
  because they need a host that it doesn't have.
- It runs on one thread. Functions share no results after the declarations, so
  several should be possible, but that has not been tried.

## Use

    goosew experiments/gosling/main.goose --target aot-x64 --wasm-memory64 --wasm-stack-reserve 256M -O2 -o gosling
    ./gosling --allow-files / -- $PWD/examples/tour.goose --stdlib $PWD/stdlib -o tour.wasm --stats
    wtime-aot --backend x64 tour.wasm -o tour
    python3 experiments/gosling/check.py ./gosling

`--dump NAME` prints the operations of a function.
