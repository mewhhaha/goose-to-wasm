# gosling: goose-to-wasm from scratch, as an experiment

Can goose-to-wasm be rebuilt with less code, steadier performance and faster
compiles? gosling is about 7,400 lines of Goose that compile Goose to Wasm
(memory64). It compiles all programs in `examples/`, itself, the whole of
`selfhost/`, and all 263 programs of twelve other Goose projects.
The goosew that it makes compiles its own source to the same bytes as the
release does. It runs on several cores, and its output is the same for any number.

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
   A body doesn't know the numbers of other functions or the addresses of texts,
   globals and arrays. It has a place for each, and `link` fills them in, in the
   order in which the program reaches them from `main`.

**Several cores** (`share`): the declarations are done once. Then the program
forks, and each process makes functions and checks lifetimes until nothing is
left. They share one large record of tables: which functions there are, who makes
them, their bodies and their lists for the lifetimes. Everything else is a
process's own, so the rest of the source knows nothing of this. Groups of
functions are checked in the order of how much work waits for them. Because
only `link` gives numbers, the output doesn't depend on who did what. Programs
with less than 200,000 bytes of source stay in one process, and so does a compile
that a helper couldn't finish: it starts again alone.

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
Medians of 5 runs. gosling is built by itself and wtime-aot.

| Program | goosew, 1 job | goosew, 4 jobs | gosling, 1 job | 2 jobs | 4 jobs |
|---|---:|---:|---:|---:|---:|
| goosew (`selfhost/`, 102,000 lines) | 1,012 ms | 425 ms | 945 ms | 537 ms | 387 ms |
| goose-surf's `ks_engine` | 3,345 ms | 2,483 ms | 1,162 ms | 793 ms | 622 ms |
| goose-tools | 909 ms | 561 ms | 495 ms | 297 ms | 204 ms |
| pen's player | 928 ms | 626 ms | 332 ms | 222 ms | 172 ms |
| scriptw | 856 ms | 426 ms | 567 ms | 389 ms | 281 ms |
| squid-lang's compiler | not measured | not measured | 3,042 ms | 1,808 ms | 1,179 ms |

| Program | Memory, goosew, 1 and 4 jobs | Memory, gosling | Module, goosew | Module, gosling |
|---|---:|---:|---:|---:|
| goosew | 382, 782 MB | 72 MB | 8.54 MB | 6.86 MB |
| goose-surf's `ks_engine` | 761, 1,312 MB | 77 MB | 7.56 MB | 5.91 MB |
| goose-tools | 297, 647 MB | 37 MB | 7.88 MB | 3.24 MB |
| pen's player | 317, 542 MB | 35 MB | 4.39 MB | 2.80 MB |
| scriptw | 358, 766 MB | 57 MB | 12.01 MB | 5.41 MB |

gosling's memory is that of its largest process. Four programs at once each take
1.7 times as long as one alone on this machine, which limits what four jobs can gain.

The released goosew is built with Clang and a profile, gosling is not. Built the
same way as gosling, by goosew and wtime-aot, goosew takes 2,133 ms for its own
source with one job. Built by gosling and wtime-aot it takes 1,771 ms.

Of gosling's 945 ms the lifetime checks are about 160, and noting down what they
need about 40 more. squid-lang's compiler takes longest, because 190 of its
functions call each other, so that their lifetimes are gone through several times.

- **Projects**: goose-codecs, goose-crypto, goose-formal, goose-https,
  goose-linux, goose-sqlite, goose-surf, goose-tools, pen, scriptw, squid-lang
  and wtime were built with gosling and ran their own tests, dd its command line
  tests. The results are those of goosew's builds. goose-formal's own tests need
  the prover Bend, so only its programs were compiled.
  scriptw was built for 64-bit memory for this, and goose-surf's Wasm for web
  pages stayed with goosew.
- **Run time**: 12 benchmarks of this repository take 0.93 to 1.27 times as long
  as with goosew, 1.05 on average. The slowest two are the sieve (1.27) and merge
  sort (1.2). The 22 of goose-crypto took 0.92 to 1.24 times as long, 1.05 on
  average, with the version before this one.
- **Steady compile time**: made-up programs of 10,000 to 84,000 lines take 3.7
  to 4.1 µs a line with one job (goosew: 4.4 to 4.8). A single function of 2,000
  to 32,000 lines takes 6.2 to 10.7 µs a line (goosew: 10.7 to 20.5).
- **Conformance**: of 2,520 programs, 2,064 are right, 248 refused, 160 print
  something else and 48 fail in another way (`check.py`).
- **Wrong programs**: of 2,777 programs that goosew refuses, `--check` refuses
  1,579. In the largest groups of the other 1,198, most break a rule that goosew
  needs and gosling doesn't, or one of those under "What it does otherwise". The
  rest are checks that it lacks.
- **Lifetimes**: of the 485 test programs that goosew refuses because an array
  that gets shorter still has references, gosling refuses 449, and 111 of the 159
  that store a reference where it outlives its target. It wrongly refuses 2 of
  the 135 that have to be accepted, and none of the 263 programs of other projects.
  Of 2,727 random programs it refused none that goosew accepts. It accepted 94
  in which a reference to an element that is gone exists: none of them uses it.
- **The price of more language**: the first version had 4,300 lines, got 1,238
  of these programs right, and compiled `selfhost/` about 15% faster.

## What it does otherwise

On purpose, where goosew's rule would cost a second pass or a copy:

- Text that is never reached isn't checked: after a `return`, in an `if` whose
  condition is a constant, and in functions that nothing uses. `--check` looks
  at unused functions too, except generic ones.
- A list of values is made from left to right, and a value that a later one
  changes is read late: `return xs, bump(xs), xs`. goosew copies here.
- An assignment that stops halfway leaves an array empty instead of as it was.
- `T[u8]` with more elements than its length can count stops the program with
  "array is full". goosew drops the upper bits of the length.
- A global `let` with a plain number is a constant. It can't be written through
  a reference.
- An optional global that may be null again is found when the program runs, and
  stops it. For variables the compiler refuses it, as goosew does.
- It doesn't need what goosew asks for because of its layout: `.copy()` for
  arrays that are passed on, final resizable fields, `linear` bookkeeping, or
  unchanged signs of numbers that are compared.

## What is missing

- Some lifetime checks, and the text and place of most error messages. Not seen is what a function
  with a shortened summary keeps or uses behind its parameters. `T[..]` counts as `T[>..]`, so a few correct programs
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
- The tables that the processes share have fixed sizes, such as 250,000 functions
  and 80 MB of code. A larger program stops with "limited array capacity exceeded".

## Use

    goosew experiments/gosling/main.goose --target aot-x64 --wasm-memory64 --wasm-stack-reserve 1G --wasm-max-pages 67108864 -O2 -o gosling
    ./gosling --allow-files / --allow-fork -- $PWD/examples/tour.goose --stdlib $PWD/stdlib -o tour.wasm --stats
    wtime-aot --backend x64 tour.wasm -o tour
    python3 experiments/gosling/check.py ./gosling

`--jobs N` sets the number of processes (default: one for each core, at most 8). `--check` only looks for errors. `--dump NAME` prints the operations of a function.
