# Finding callers in recursive lifetime checks

The old checker already skipped unchanged functions. When a summary changed, it
walked the whole group to find its callers, searching the outgoing targets of
each member that was not already marked. The new checker builds one reverse
edge per distinct internal call while waiting for external summaries. A changed
summary walks just its own list. Pending bits coalesce duplicate updates.

A slot is the distance from the last member, so the lowest pending bit is the
next function in the old order. Clearing that bit before visiting allows a
self-call to enqueue itself again. The mask excludes the current and earlier
slots until the next round. This preserves the twelve-round limit and the final
diagnostic pass even for summary changes that are sensitive to order.

Group discovery, priority, waits for other groups and publication of DONE
are unchanged. Each worker uses private scratch for its largest group so far:
two i32 fields per internal edge and one bit per member rounded up to words.
The forward table adds one i32 per instance. The old shared stale flag is gone.
No changes to summary equality, coarse summaries or the existing limits on
what lifetime analysis can detect are claimed.

## Work and equivalence

The January 1 Squid snapshot has a group of 258 functions. The 190-member
ring is a synthetic size match to the README, with a different call graph.
The untimed single-worker trace compares visits, group and round boundaries,
diagnostic flags, summary hashes, cut IDs, carried parameters, nodes and items.
The two schedules produced identical traces and diagnostics. These counts
exclude the common forward pass that checks dependencies between groups.

| Input | Visits | Scan members tested | Forward edges searched | Reverse edges built | Reverse edges followed |
|---|---:|---:|---:|---:|---:|
| Squid | 14,714 | 225,871 | 1,516,933 | 2,741 | 3,993 |
| selfhost | 4,480 | 92,745 | 361,174 | 1,436 | 2,515 |
| ring190 | 383 | 36,290 | 36,290 | 190 | 191 |
| ring2048 | 4,099 | 4,196,352 | 4,196,352 | 2,048 | 2,049 |

Within Squid's 258-function group alone, the old search tested 122,550
members and inspected 1,056,238 outgoing targets. The new checker built 656
reverse edges and followed 1,051. Both made 634 summary visits over six
rounds. Reducing the cost of each visit remains a separate problem.

The 18 tests in `tests.test_gosling` passed. Direct `--gosling --check --jobs 1`
matched exit status, stdout and stderr on all 5,056 unique conformance inputs
(3,249 accepted and 1,807 rejected). The driver equivalence run compared 10,885
cases with zero differences. Regenerating the self-hosted C gave the baseline SHA-256
`e677f88b52cf4c33a2a69d0e8ad553da28485db8db960ce2db543a5eb060e417`.

## Timings

Linux x86-64, AMD EPYC 9V74 guest, GCC 14.2.0, GNU C11 -O2 without a profile.
The baseline was built with six units and verified. For the candidate the
unchanged driver objects were linked with the new Gosling built from the same
seed. The commands below rebuild both from source. Each sample starts a new
process using `--gosling`, which bypasses the classic compiler. The runner
checks Wasm SHA-256 and stderr across versions, repetitions and job counts.
It records the actual worker count. One exploratory four-job Squid run retried
serially. The runner excludes both halves of any such pair from timing medians
and reports them separately. No retries occurred in the six measured pairs.

Each row gives medians in milliseconds after one warm-up pair. Pairs alternate
which compiler runs first. Lifetime includes ordering and checking. Wall includes
startup and file output. The last column counts pairs in which the worklist
finished the whole compile faster. [Raw observations](samples.csv) include
the initial six pairs and the longer synthetic repeats shown below.

| Input | Jobs | Lifetime scan | Lifetime worklist | Wall scan | Wall worklist | Faster pairs |
|---|---:|---:|---:|---:|---:|---:|
| selfhost | 1 | 195.519 | 211.121 | 1,919.783 | 1,876.099 | 4/6 |
| selfhost | 4 | 166.904 | 148.869 | 750.040 | 854.511 | 3/6 |
| squid | 1 | 1,643.659 | 1,556.017 | 5,737.323 | 5,672.776 | 5/6 |
| squid | 4 | 1,373.282 | 1,562.979 | 3,336.642 | 3,172.356 | 2/6 |
| ring190 | 1 | 0.661 | 0.456 | 9.080 | 9.504 | 20/40 |
| ring2048 | 1 | 22.606 | 4.208 | 51.667 | 34.722 | 34/40 |
| ring2048 | 4 | 41.615 | 12.510 | 88.152 | 65.370 | 34/40 |

The 2,048-function ring consistently benefits from eliminating quadratic
searches. At 190 functions the median lifetime saving was about 0.2 ms and
wall time was a tie by paired wins. Squid shows no reliable overall speedup.
Single-worker lifetime analysis fell 5.3% while four-worker time rose 13.8%.
The four-worker wall median fell but only two of six pairs improved.
Selfhost also varied in both directions. The visit counts explain the limit
of this approach. It avoids searching for callers but still interprets the
same traces and constructs the same summaries.

## Reproduce

The measurements above used b4f8bed4e6ff4255f696ae8d5a383c00a7f8c59e.
For a fresh comparison after PR #154, use the same compiler sources for
both builds and restore just the old life.goose in the baseline. This keeps
the C backend, seed and runtime identical. The new suite includes more tests.

Run from the repository root on Linux with Python 3 and GCC. Use a disposable
copy of Squid. Both compilers reject the unmodified snapshot before lifetime
checking. The two edits below put the Layout initializers in declaration order
and expand the dictionary lookup to its body in stdlib/dictionary.goose.

```sh
set -eu
d=$(mktemp -d)
base=14e2263750f27f7af729ec2133833dfa16de3ebd
mkdir "$d/before" "$d/squid"
cp -R gosling "$d/before/"
git show "$base:gosling/life.goose" > "$d/before/gosling/life.goose"
git -C ../squid-lang archive b7c456149d5f75edf9c8917b6d759a8712d24738 | tar -xf - -C "$d/squid"
sq="$d/squid/compiler-goose"
python3 "$sq/build.py" --generate-only --stage-timeout 120
sed -i '/flat_owners: flatOwners(),/{N;s/\(.*flat_owners: flatOwners(),\)\n\(.*owner_table: directoryStart(),\)/\2\n\1/;}' "$sq/src/direct/runtime.goose"
sed -i 's/return self_\.members\.contains(value), err/return dict_probe(self_.members, value) >= 0, err/' "$sq/src/check/ordered_membership.goose"

python3 scripts/bootstrap.py --verify --cc gcc --jobs 6 --cache-dir "$d/cache" \
    --gosling-dir "$d/before/gosling" --build-dir "$d/scan"
python3 scripts/bootstrap.py --verify --cc gcc --jobs 6 --cache-dir "$d/cache"
python3 -m unittest tests.test_gosling
python3 gosling/bench_life.py "$d/scan/bin/goosew" build/bin/goosew \
    --squid "$sq/src/main.goose" --pairs 6 > "$d/timings.jsonl"
python3 gosling/bench_life.py "$d/scan/bin/goosew" build/bin/goosew --rings-only --pairs 40 > "$d/rings.jsonl"
python3 tests/output_equivalence.py --baseline "$d/scan/bin/goosew" \
    --candidate build/bin/goosew --output-dir "$d/equivalence" --jobs 5
```

For a separate, untimed comparison of the analysis itself, continue in the same
shell. The trace helper edits the two disposable copies. Use one job so instance
numbers, cut set IDs and the order between groups are comparable.

```sh
root=$PWD
cp -R native "$d/"
for version in before after; do
    mkdir "$d/$version-trace"
    t="$d/$version-trace"
    src="$root/gosling"
    if test "$version" = before; then src="$d/before/gosling"; fi
    cp "$src"/*.goose "$src/program.h" "$src/native.c" "$t/"
    python3 bench/results/2027-01-01/gosling-worklist/trace.py "$t"
    (cd "$t"
     GOOSEW_COMPILER=classic "$d/scan/bin/goosew" main.goose --stdlib "$root/stdlib" --target c --standalone -O2 -o gosling.c
     gcc -w -O0 gosling.c native.c -lm -ldl -pthread -o gosling)
    "$t/gosling" "$sq/src/main.goose" --stdlib stdlib --library --jobs 1 --check > "$t/log" 2> "$t/err"
    grep -v '^work ' "$t/log" > "$t/visits"
    awk '$1=="work"{p+=$2;e+=$3}END{print p,e}' "$t/log"
done
cmp "$d/before-trace/visits" "$d/after-trace/visits"
cmp "$d/before-trace/err" "$d/after-trace/err"
```
