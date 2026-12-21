# Appending a constructed array, 2026-12-21

[The workload](append.goose) appends 500,000 four-element results and sums the resulting array. Every execution printed `2000000 500002000000`. The [spec tests](../../../../tests/test_spec_rules.py) also inspect the receiving storage and exercise conditional results, empty runs and captured variables.

After qualification finished, the median of 12 pairs showed an 18.6% reduction in runtime on this workload. Emitting C for the compiler itself took 1.2% longer. The emission times overlap across versions.

| Measurement | Baseline wall (ms) | Candidate wall (ms) | Baseline CPU (ms) | Candidate CPU (ms) |
|---|---:|---:|---:|---:|
| Append and sum | 14.10 | 11.48 | 13.73 | 11.11 |
| Emit compiler C | 823.62 | 833.11 | 776.41 | 782.74 |

## Method

Compare `7b8232a7` with the compiler in this change on Linux x86-64, Ryzen 7 3800X, Clang 23.1.7. Bootstrap both with `scripts/bootstrap.py --verify --cc clang-23 --jobs 8`. Both reached a fixed point. Executable SHA-256 values are `744d84993e43c7e5e2d840794f0ecf54cfca9c8c2d38d94d9163f8850c712a20` and `6538d2d1718730754798be3646117a54904b4d6d4b4647e1a9c1bcdd4033754b`.

Run each compiler on the same inputs from the candidate checkout. Pin commands to logical CPU 6 with `taskset -c 6`. Use a scratch directory for the output paths.

```sh
"$compiler" bench/results/2026-12-21/append-run/append.goose --stdlib stdlib --target native -O2 --jobs 1 -o "$scratch/append.c"
clang-23 -std=gnu11 -O2 -pthread "$scratch/append.c" -lm -ldl -o "$scratch/append"
"$scratch/append"
"$compiler" selfhost/main.goose --stdlib stdlib --target native -O2 --jobs 1 -o "$scratch/emit.c"
```

[Samples](samples.csv) measure the last two commands separately, including process startup. Alternate which version runs first and discard one warm-up pair. CPU time includes child user and system time. The compiler measurement ends at C emission.

## Earlier runs

The rejected version copied the array header and tracked an extra mapping between the temporary and destination. In a separate run with single-job bootstrap builds, median wall time went from 24.45 to 30.81 ms. Removing the extra mapping and copy in generated C reduced median CPU time from 28.21 to 16.80 ms in a 15-run trial. The compiler now uses the receiving local directly.

The first two measurements of the final code overlapped the test suite. Median runtime changed from 20.11 to 15.28 ms and from 14.79 to 11.85 ms. Median C emission time changed from 977.66 to 1193.91 ms and from 829.23 to 837.09 ms. The host load varied across runs.
