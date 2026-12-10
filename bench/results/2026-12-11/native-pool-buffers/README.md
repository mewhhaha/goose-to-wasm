# Native pool freelists and Squid cold compile time

A Squid release build compiled with heap-backed pool freelists took **11.58 ms** across seven LangArena ports, down from **12.12 ms** with the previous native runtime. The installed goosew took **6.83 ms** on the corresponding Goose ports. Each figure is the equally weighted mean of seven per-port medians. In 210 paired Squid builds the median saving was **0.47 ms**, with 139 wins. All seven Squid output hashes matched their baseline. Sieve made 333 guarded region mappings, down from 372. [Individual timings](cold-compile.csv)

| Port | Squid before, ms | Squid after, ms | Installed goosew, ms |
| --- | ---: | ---: | ---: |
| CRC32 | 10.81 | 10.15 | 6.45 |
| Custom hash | 11.62 | 11.69 | 7.11 |
| Fannkuch | 11.53 | 10.98 | 6.91 |
| Mandelbrot F32 | 13.11 | 12.54 | 6.51 |
| Sieve | 10.94 | 10.40 | 6.62 |
| Merge sort | 13.50 | 13.10 | 6.86 |
| Quicksort | 13.30 | 12.22 | 7.35 |

The workload used Squid commit `1c93c4653744`, Goose baseline `91310423b12d`, Clang 23 at `-O2`, and an AMD Ryzen 7 7800X3D on Linux. Each trial launched a fresh compiler on CPU 6 with warm filesystem caches. After one warmup, each of 30 rounds randomized port and compiler order. Squid ran `build PORT.sq OUT.wasm --prelude std/prelude.sq --std-root std`. Goose ran `PORT.goose --target wasm-direct -O2 --no-daemon --stdlib STDLIB -o OUT.wasm`. The freshly bootstrapped goosew recorded 7.01 ms. Its changed native C did not match the shipped profile identity, so only the installed goosew used its pinned PGO profile. Both Squid arms used the ordinary unprofiled release build.

## Retained memory

A single-worker project session built Gdev, overlaid the Sieve source at its entry, repeated the small build, and restored Gdev. Both compilers produced identical Wasm at each revision. At the final revision, process RSS was 546.8 MiB before and 558.5 MiB after. The replacement retained 0.78 MiB of buffer capacity across 255 descriptors in a separate inspection. With transparent huge pages disabled on both processes for diagnosis, the same revision ended at 495.8 MiB before and 495.0 MiB after. The system default was transparent huge pages enabled. At eight frontend workers, repeated Gdev builds produced the same two Wasm digests on both compilers. [Memory measurements and output hashes](memory.json)

## Qualification

The bootstrap reproduced its output. The default conformance suite ran 11,719 rows with two recorded gaps. Split native units passed all 6,940 rows. Memory64 ran 4,779 rows with six recorded gaps. The native runtime suite covered release and sanitizer builds, including relocation under nested watermarks, oversized-buffer reclamation, image transfer and teardown.

Of 10,721 compiler equivalence comparisons, 2,842 emitted native C files changed. Replacing the four edited embedded headers with their baseline contents reproduced the baseline hashes in every case. The other comparisons matched directly. The first unit run picked up Node 24 without JSPI and could not find the runners from its isolated installation. Rerunning the suite with Node 26 and the runner resources ran 244 tests with two skips and no failures.
