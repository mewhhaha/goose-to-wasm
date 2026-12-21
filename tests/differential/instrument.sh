#!/bin/sh
# Build the same generated C with LLVM source branch counters and edge feedback.
set -eu
compiler=$1
out=$2
cc=${CC:-clang}
mkdir -p "$out"
"$compiler" selfhost/main.goose --stdlib stdlib --target native -O2 --standalone --jobs 1 -o "$out/compiler.c"
"$cc" -std=gnu11 -O0 -fprofile-instr-generate -fcoverage-mapping \
    -fsanitize-coverage=edge,trace-pc-guard,no-prune -c "$out/compiler.c" -o "$out/compiler.o"
"$cc" -std=gnu11 -O2 -c tests/differential/edges.c -o "$out/edges.o"
"$cc" -Wl,--wrap=_Exit -fprofile-instr-generate "$out/compiler.o" "$out/edges.o" -lm -ldl -pthread -o "$out/instrumented"
