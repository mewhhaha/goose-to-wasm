# gosling: goose-to-wasm from scratch

Can goose-to-wasm be rebuilt with less code, steadier performance and faster
compiles? gosling is about 11,000 lines of Goose that compile Goose to Wasm,
for memories of 64 and 32 bits, and to C. It compiles all programs in `examples/`, itself, the whole of
`selfhost/`, and all 263 programs of twelve other Goose projects.
The goosew that it makes compiles its own source to the same bytes as the
release does. It runs on several cores, and its output is the same for any number.

It is part of the goosew program, and the default for everything that goosew makes.
`--compiler classic` or `GOOSEW_COMPILER=classic` chooses goosew's older compiler. That one
still does a few options (see "What is missing"). It also takes over if gosling itself stops with a
fault, and says so. A program that gosling refuses is refused, with gosling's errors.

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
     earlier ones cover, while each operation is made. It knows between which
     numbers a value is, so an index that can't be wrong needs no check. Bytes that
     are put together to a number are read at once. There is no pass that
     looks for patterns later. `match`, and `if`s that compare one variable with
     five numbers or more, jump straight to the right case.
   - `emit` goes over the list three times: what is used (from the back), what
     stays on Wasm's stack (from the back), bytes (from the front).
   - The tree and the list are dropped again. Memory does not grow with the
     program's bodies.
3. **Lifetimes** (`trace`, `life`): while a function is made, it leaves a short
   list of what matters for its references: where each comes from, where it is
   used, which arrays get shorter and which variables end. Once all functions
   are known, `life` goes through the lists, callees first, and writes a summary
   of each function for its callers. Inside a recursive group the worker lists
   each function's callers once. A changed summary marks just those callers in
   a bit set. It visits them in the same reverse order each round. A caller
   whose turn has passed waits for the next round, including a self-call.
   After twelve rounds with changes, all members get one final reporting pass.
   No text or tree is read again. A summary that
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

**C** (`c`) comes from the same lists of operations as Wasm. `emit` writes each function as one
of C with the same variables, and the C compiler does the rest. Addresses are numbers of 64 bits
and arrays have their rooms as in Wasm, but in address space that the program reserves when it starts.
Only an address that is loaded from or stored to is written as a pointer: a compiler may assume
that pointers never pass the end of what they point to, which isn't so for other numbers.
`program.h` is what such a program needs around it, on top of the runtime in `native/runtime`:
threads, files, and functions that C can call. The file can be compiled in several units like
that of the older compiler (`G_UNITS` and `G_UNIT`), against a runtime of its own (`--emit-runtime`),
or as a library with a header (`--shared`, `--header`).

**Coroutines** (`coroutine`): each becomes two functions, one that starts it and one
that goes on. The second jumps to where it stopped. Variables live in the coroutine's
own struct, which has room for those of all its blocks, so there is no pass that finds
out which of them are needed after a `yield`. A coroutine is a value like any struct: it can
be in arrays, and nothing is allocated for it.

**What types promise** is checked along the way, without a pass of its own over the text:

- `linear` (`linear`): a value that has to be given away exactly once gets a number,
  and lowering notes in the function's list who holds it and who gives it on. A program
  that uses `linear` has these notes followed along every way through its functions.
- Indexes of one array (`u32 in nodes`): the array is part of the number's type. `as`
  compares the number with the array's length once, and no use of it is checked again.
  A program with such types may not make these arrays shorter, which `life` looks for.
- `checkfree`: a check that `ir` can't drop is noted in the function's list. `life` reports
  the ones that a `checkfree` function still has, also through the functions that it calls.
  So what such a function may do follows from what gosling can show about its numbers.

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
  most of them hold short texts. An array whose elements have arrays has a second
  part behind its elements. Their bytes go there in the order they are pushed, and
  all of it is free again when the array is emptied.
- **No work repeats per nesting level.** What is known is kept in logs and
  taken back where branches meet.

Rare forms pay for themselves. Calls are followed by a check for `return from`
only where one can pass through them. A variable that turns out to need an
address makes its function start again, instead of a pass that looks ahead.

## Results

Linux x64, 4 cores, 2027-01-01, against goosew v2026.6-37 and wtime v0.18.61.
Medians of 3 runs. Both compilers are native programs made by goosew and Clang,
goosew with a profile, gosling without.

| Program | goosew, 1 job | goosew, 4 jobs | gosling, 1 job | 2 jobs | 4 jobs |
|---|---:|---:|---:|---:|---:|
| goosew (`selfhost/`, 102,000 lines) | 826 ms | 341 ms | 527 ms | 328 ms | 221 ms |
| goose-surf's `ks_engine` | 2,858 ms | 2,169 ms | 674 ms | 468 ms | 370 ms |
| goose-tools | 729 ms | 468 ms | 269 ms | 170 ms | 120 ms |
| pen's player | 698 ms | 496 ms | 185 ms | 133 ms | 102 ms |
| scriptw | 653 ms | 303 ms | 299 ms | 190 ms | 137 ms |
| squid-lang's compiler | not measured | not measured | 1,606 ms | 966 ms | 648 ms |

| Program | Memory, goosew, 1 and 4 jobs | Memory, gosling | Module, goosew | Module, gosling |
|---|---:|---:|---:|---:|
| goosew | 382, 733 MB | 74 MB | 8.55 MB | 6.82 MB |
| goose-surf's `ks_engine` | 761, 1,310 MB | 79 MB | 7.56 MB | 5.87 MB |
| goose-tools | 298, 676 MB | 39 MB | 7.88 MB | 3.21 MB |
| pen's player | 317, 531 MB | 37 MB | 4.39 MB | 2.79 MB |
| scriptw | 359, 771 MB | 58 MB | 12.01 MB | 5.40 MB |

Over 31 programs of other projects, gosling's modules have 45% fewer bytes than goosew's.

gosling's memory is that of its largest process. Four programs at once each take
1.7 times as long as one alone on this machine, which limits what four jobs can gain.

gosling can also be built by itself and wtime-aot. It then takes 945 ms for
`selfhost/` with one job. goosew built that way takes 2,133 ms.

Lifetime checks are about a fifth of gosling's time. squid-lang's compiler takes longest, because 190 of its
functions call each other, so that their lifetimes are gone through several times.
See the [worklist comparison](../bench/results/2027-01-01/gosling-worklist/)
for the cost of finding callers and timings on a later Squid snapshot.

- **Projects**: goose-codecs, goose-crypto, goose-formal, goose-https,
  goose-linux, goose-sqlite, goose-surf, goose-tools, pen, scriptw, squid-lang
  and wtime were built with gosling and ran their own tests, dd its command line
  tests. The results are those of goosew's builds. goose-formal's own tests need
  the prover Bend, so only its programs were compiled.
  scriptw was built for 64-bit memory for this. goose-surf's scene for web pages
  works with 32-bit memory, without a change to its JavaScript.
- **Run time**, compared with goosew's builds: 12 benchmarks of this repository take
  1.01 times as long on average (0.86 to 1.1, which is also how much they vary),
  goose-crypto's 23 the same time (only P-256 is slower, 1.08), goose-codecs 0.97.
  goosew itself compiles in 0.95 of the time, scriptw's compiler takes 0.6 to 0.73
  for React, and 12 scripts in goose-surf's engine 0.68 to 1.14, 0.94 on average.
- **C**: this compiler itself as C takes 67 ms instead of 90 with the older compiler and has 4.4 MB
  instead of 7.9. Clang then needs 18.3 s instead of 24.2. The program is 11% smaller and
  3% slower. The 12 benchmarks of this repository take 0.93 of the time, 0.98 without the one
  that only calls itself. goose-crypto, squid-lang, dd and pen were built this way too and pass the tests
  that they pass with the older compiler. dd's server has 10.8 MB instead of 20.
- **Small programs**: `examples/squares.goose` takes 3.2 ms, `examples/tour.goose` 3.9 ms.
  Programs of less than 8 KB without imports don't start helpers.
- **Steady compile time**: made-up programs of 10,000 to 84,000 lines take 3.7
  to 4.1 µs a line with one job (goosew: 4.4 to 4.8). A single function of 2,000
  to 32,000 lines takes 6.2 to 10.7 µs a line (goosew: 10.7 to 20.5).
- **Conformance**: of 2,485 different programs that run, 2,335 are right, none is refused, 129
  print something else and 21 need a host that the test doesn't give them.
- **The contracts of this repository** (`tests/conformance.py`, 32 bits on V8 and as C), with
  the older compiler only for its own options: 4,001 of 4,646 pass. They hold each program several times. The others
  are the 129 programs that print something else, and 441 times one of the programs below that
  only the older compiler refuses.
- **Wrong programs**: of 2,777 programs that the older compiler refuses, gosling refuses
  1,825. The other 952 work as written, stop when they run, or break one of the rules under
  "What it does otherwise". None reads memory that is gone: in a build for this test every
  function, block and shortened array filled its memory with other bytes when it ended, and
  what they print stayed the same.
- **The test scripts of this repository** (`tests/test_*.py`) run with
  `GOOSEW_COMPILER=gosling` too. What fails there counts goosew's own instructions,
  sections or cache files, or looks into the nodes of a pool.
- **Random programs**: 15,000 of structs, references, arrays, enums, blocks and
  overloads (90,000 functions) print the same as with goosew, and so do 2,500 about
  blocks and functions inside functions, with returns out of both. So do 2,258 with
  arrays of texts and of structs with arrays, and arithmetic on whole structs.
- **Random programs with bytes**: `to_bytes` and `from_bytes` of 2,500 programs with random types
  (arrays with a length of any size, varints, enums of both kinds, pads, distances) give the same as
  with goosew, also for bytes that were changed.
- **Random programs with coroutines and distances**: 767 random programs that start,
  resume, move and drop coroutines print the same as with goosew. So do 12,000 that
  move structs and arrays with distances around, compared with a model in Python,
  because goosew refuses most copies of these.
- **Random programs for the promises of types**: 10,000 programs with `linear` values are
  refused or accepted like by goosew, except where goosew is stricter about ways that
  can't be taken. 9,200 with loops that count, arrays and indexes of one array print the
  same or stop at the same place.
- **Warnings**: for the 331 programs of other projects goosew gives 5,374.
  gosling gives 5,358 of these, and 591 more about the same kinds of text.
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

- Text that is never reached isn't checked: after a `return`, and in an `if`
  whose condition is a constant, or is known where the function is called from. Functions that
  nothing uses are checked, except generic ones.
- A list of values is made from left to right, and a value that a later one
  changes is read late: `return xs, bump(xs), xs`. goosew copies here.
- An assignment that stops halfway leaves an array empty, or as it was when its
  new value was made apart.
- `T[u8]` with more elements than its length can count stops the program with
  "array is full". goosew drops the upper bits of the length.
- An optional global that may be null again is found when the program runs, and
  stops it. For variables the compiler refuses it, as goosew does, except where only a function
  that a loop calls makes it null for the next time.
- It doesn't need what goosew asks for because of its layout: `.copy()` for
  arrays that are passed on, arrays inside `root` structs alone, final resizable
  fields, a given order of the fields in a constructor, or unchanged signs of
  numbers that are compared. A function that calls itself can hold any values
  meanwhile. Sizes, patterns and `const if` can name a local constant.
- A `defer` runs after the result is made, so it doesn't change it. goosew
  refuses a `defer` that names the result.
- That a reference for `index_of`, `free_ref` and the like belongs to the array,
  and that a pool is declared `reusable`, is checked when the program runs, unless
  the compiler can tell.
- A value that `if` or `match` chooses between an `f32` and a number without a type is an `f64`.
- A constructor can give fields in any order. They get their values in the order in which they
  are written, and defaults come last.
- A `linear` value that is known to be `null` needs not be given away.
- New values of a struct or array are made apart if they read the old ones.
- `os::trim_memory` gives memory back only in programs made through C: what is behind the end of
  global arrays and above the arrays of the running functions. `trim` of a slice pool does there too.
- `bytes_of` of elements that gosling keeps in another form (arrays with a length of their own,
  varints, `E..`, distances) gives a copy of the bytes. Spare slots and pads are 0 in bytes, where
  goosew leaves what was there, and `from_bytes` also takes structs without fields.
- `as!` makes a reference to a value of another type only for reading. In an array without a
  fixed size it then sees where the elements are, not the elements.
- What `print` was given before an argument that stops the program is printed.
- A value with distances (`&<u32>`) can be copied, which goosew refuses. What leads
  into the value itself leads into the copy, everything else to the same place as before.
- `T[>..<]` may hold distances to its own elements (`&<u32>`), as `T[>..]` may. After a swap or a
  removal such a distance leads to whatever element is there now.
- `const` in a type argument says nothing about the fields of that type.
- A distance is refused if it leads into another array or struct as far
  as the compiler can follow it. Otherwise the program stops when it doesn't fit.
- A reference may be kept anywhere. Only its use is refused, once what it leads to has
  ended or its array got shorter. goosew refuses to keep it.
- Globals get their values when the first one needs them, in any order. Only one that needs
  its own value is refused.
- Of several functions that fit a call, one that takes the value itself goes before one that
  takes a reference. Only two that fit equally well are an error.
- Lengths that differ between branches, arrays anywhere in a struct, and types of parameters that
  aren't declared (they stand for any type) are all fine.
- An array whose elements have different sizes can't be cleared if something outside of it
  can keep a distance to an element, whether or not that distance is used again.
- A thread can't use a `var` global that holds references, as it has its own copy of it.
- The folder of a package from git has the repository's address in its name.

## What is missing

- Some lifetime checks. Not seen is what a function
  with a shortened summary keeps or uses behind its parameters. `T[..]` counts as `T[>..]`, so a few correct programs
  are refused.
- The room of each growable array is fixed when the program is linked, so a
  program with little memory and many arrays has little for each. A memory
  has its full size from the start: 4 GiB, or 16 GiB with `--wasm-memory64`. Linux and macOS only
  count what is used. Windows sets all of it aside for each instance, so for each thread too, and
  a program with threads can fail to start there. A smaller `--wasm-max-pages` helps.
- A function that calls itself can go deep while it holds no growable arrays over that call: what
  isn't needed any more takes no room meanwhile. With 32-bit memory about 25 to 50 calls can each
  hold one or two arrays, and the program stops with a message where there is no more room.
- `checkfree` functions need what gosling can show. In a loop that is what two lengths have to
  do with each other, if it holds again at the end, and the lengths of local arrays that nothing changes.
- With `--target aot-aarch64` a program gets 64 GiB, as wtime-aot allows no more there. A module
  for 64-bit memory that goes to `wtime-aot --backend aarch64` by hand needs `--wasm-max-pages 262144`.
- The older compiler still does `--c-split-dir`, `--region-stats`, `--profile`,
  the flags that change its own layout, such as `--wasm-word-views`, and the output of `--parse`,
  `--tokens` and `--dump`. It is also the one in the portable `goosew.wasm`.
- The reserve for a stack chosen when the C is compiled (`-DGS_STACK_RESERVE`)
  instead of with `--stack-reserve`.
- The warning for a local that is copied when it is returned, and the layouts of
  goosew with several memories.
- 129 test programs compile and print something else. Each was looked at, and
  none of them shows a fault. Ten files also differ on this machine with goosew and
  wtime-aot, mostly because they need a host that it doesn't have. The causes of the others:
  - The value of an array is read at another moment than in goosew, when the same
    expression changes it or stops halfway. This is the largest group.
  - A function that returns `u8[u8]` with more elements than the length can count
    stops with "array is full" instead of wrapping.
  - Programs that look into pools: the numbers that pools give out, and when they
    give memory back.
  - Distances of 32 bits between separate growable arrays, details of custom print
    functions, and the bytes of a `varint`, which has eight of them here.
- The tables that the processes share have fixed sizes, such as 250,000 functions
  and 80 MB of code. A larger program stops with "limited array capacity exceeded".

## Use

    python3 scripts/bootstrap.py                      # build/bin/goosew, with gosling in it
    goosew examples/tour.goose --target aot-x64 --wasm-memory64 -O2 -o tour
    goosew --gosling examples/tour.goose --stdlib stdlib -o tour.wasm --stats
    python3 gosling/check.py build/bin/goosew
    python3 -m unittest tests.test_gosling

With `--gosling` as its first argument, goosew is gosling, with gosling's own flags:
`--memory32`, `--debug` (stops at numbers that don't fit),
`--jobs N` (processes; default: one for each core, at most 8; on Windows always one),
`--check` (only looks for errors), `--names`, `--max-pages N`, `--grow` (memory grows
as it is needed, for engines that don't reserve it), `--wasm-stats`, `--wasm-deps`,
`--dump NAME` (the operations of a function), and for C `--c`, `--host` (functions for a program
in C, without `main`), `--header F`, `--own-runtime`, `--emit-runtime F`, `--stack-reserve N`. goosew starts itself that way.
`native.c` is what gosling needs from the system. gosling can also be a program of
its own, built by wtime-aot. That one needs `--allow-files / --allow-fork --` before its arguments:

    goosew gosling/main.goose --target aot-x64 --wasm-memory64 --wasm-stack-reserve 1G --wasm-max-pages 67108864 -O2 -o gosling-aot
