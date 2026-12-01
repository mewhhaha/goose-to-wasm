# Prepare a private Blot2 checker before ordered launch

A same-process checker thread can install the late batch's `describe`
and `validate` results at ordered demand. In the first matched sample,
preparing the worker's destination pages while the preceding checker
runs cuts staging from **11.21 ms to 1.62 ms**. The thread still copies
12.17 MiB of live state at the dependency boundary. This preserves the
ordinary checker order and keeps the coordinator's arenas writable.
[First prepared install](fit-smoke.json).

## Copy only the state the batch uses

The worker starts when the ordered compiler enters
`zig_project_server_loop.goose`'s `run`, after checking `processSingle`.
It checks the same three-function prefix as the previous demand-order
batch through both publications. Its private Program and Checker reuse
the established array header layout. They rebind 95 references,
preserve aliases, and use a local native region registry. At demand the
existing receipts guard the coordinator's input state and install the
relocated rows. The plans still come from frozen Blot2 and the same
parser configuration. [Previous batch](../checker-body-batches/README.md).

A full native image copies **303.36 MiB** and takes 55.40 ms to stage
in the first run. A separate access trace opens a private page on its
first access. It observes 3,115 pages across 1,036 ranges through the
second publication. That covers 12.17 MiB, or 4% of the full image.
The sparse image copies those pages and keeps the ordinary shape and
append capacity. Its first screen stages in 10.86 ms. That initial
version did not yet protect the omitted ranges on Linux, so its timings
are exploratory. [Dense proof and trace](smoke.log.gz) ·
[Initial sparse screen](sparse.json).

The first fault injection omits all node pages and times out. The
Linux reservation starts its usable range writable, so the worker
reads the unfilled pages as zeros. The corrected image makes the
inherited prefix inaccessible before opening the selected ranges.
Both the direct and packed variants now reject at slot 51, page 5947,
and the ordinary checker produces exact Wasm, diagnostics and the
specialization audit. This stays confined to the worker view.
[Initial rejection](guard.json) · [Corrected fallback](guard-fixed.json).

The corrected direct-copy output matrix covers jobs 1, 4 and 8 for
checked IR and Wasm64. All 18 processes match the reference output and
warnings, and every candidate matches the ordered specialization,
binding and head audit. All six worker cases install `validate`.
The two one-job cases also install `describe`. Four slower workers
fall back to the ordinary check on that demand. The six cases have
zero guard misses. [One-job IR](proof-ir-1.json) ·
[Four-job Wasm](proof-wasm-4.json) · [Eight-job Wasm](proof-wasm-8.json).

## Move page preparation before the boundary

The packed variant copies the selected ranges into one file-backed
buffer and lets the checking thread map those ranges into its address
space. A screen with gaps of up to four pages coalesced copies 17.23 MiB
and uses 415 destination mappings. Synchronous staging takes 9.89 ms
and the worker spends another 2.19 ms mapping. Both results install in
that sample. The coalescing variants trade fewer mapping calls for
larger copies. The initial comparison happened under changing host
load. [Packed screen](packed-smoke.json) · [Coalesced plans](coalesce-4.json).

The prepared variant starts a helper at `mainEntry`. It reads only the
page plan, reserves private storage, protects gaps, and commits the
selected pages. At the `run` boundary the worker takes the prepared
ranges with matching region sizes, then copies the ordered bytes and
checks the batch. The first implementation rejected the complete
image when a region had no inherited bytes to prepare. The working
path gives empty regions their ordinary reservation and can stage an
unmatched live region at the boundary. The first successful sample
prepares the selected pages in 9.06 ms before the boundary, waits
1.33 µs for the helper there, and stages the live state in 1.62 ms.
Both worker results install with exact Wasm and the expected
specialization order. [Initial shape fallback](primed-smoke.json) ·
[Prepared install](fit-smoke.json).

The prepared image also matches IR, Wasm, warnings and ordered
state at 1, 4 and 8 jobs. Each candidate installs `validate`.
The one-job IR and eight-job Wasm cases install `describe` too.
Every other case takes the ordinary path at that earlier demand.
Omitting the selected node pages in the prepared view rejects the
worker at the same slot and page and preserves the exact output.
[Prepared one-job IR](primed-ir-1.json) ·
[Prepared eight-job Wasm](primed-wasm-8.json) ·
[Prepared fallback](primed-guard.json).

## Measure staging and ordered checking together

Seven rounds rotate six arms in the same Clang 23.1.5 `-O2`
executable. The compiler emits direct Wasm64 at `-O0 --jobs 8`
without a cache or Wasm runtime. All 42 outputs match, including
the warnings and the specialization audit on every instrumented arm.
Times below are medians, except for the per-round window difference.
The window runs from launch through worker reap.

| Worker image | Staging | Results installed out of 14 | Window change vs fork |
| --- | ---: | ---: | ---: |
| Fork | | 12 | |
| Sparse private thread | 8.26 ms | 14 | −3.80 ms |
| Packed private thread | 6.02 ms | 7 | −5.53 ms |
| Prepared private thread | 1.46 ms | 14 | −11.36 ms |

Preparing the image cuts staging by 6.81 ms at the paired median
against staging all selected pages at launch. Before the cut the
helper spends 7.92 ms preparing storage. At the cut the coordinator
waits about 1 µs for it. In the launch-to-reap window, the prepared
worker uses 5.06 ms less coordinator system CPU than fork. The
window difference has a resampled interval of −15.66 to −5.00 ms.
Against the no-worker observer the same window takes 0.77 ms more
at the paired median, with a resampled interval of −2.73 to +4.93 ms.
[Matched timing results](paired.json) · [Paired analysis](paired-summary.json).

This series includes the ordered state audit, which writes the same
tables in all instrumented arms. The ordinary arm skips that audit.
The separate cold series leaves audit output disabled to compare
the whole compile under matched output costs.

After both results are published the worker can dispose of its private
regions immediately. The installed packets use their own buffers, so
the coordinator can still consume them after that release. The first
audited run spends 2.84 ms in worker release and under 1 µs in
coordinator release. Both installs and the ordered audit match.
The release matrix matches IR, Wasm, diagnostics and the ordered
audit at 1, 4 and 8 jobs. Each candidate installs `validate` and
the eight-job Wasm case also installs `describe`.
[Asynchronous release proof](release-proof.json) ·
[One-job IR](release-ir-1.json) · [Eight-job Wasm](release-wasm-8.json).

All 52 builds in the cold repeat match Wasm and warnings. The
asynchronous variant installs 24 of 26 results. It reduces coordinator
release by 2.99 ms and coordinator system CPU through reap by 4.26 ms
at the paired medians against synchronous release. The cold difference
against ordinary checking is −49.72 ms at the paired median, with a
resampled interval of −404.01 to +195.42 ms. The candidate wins seven
of 13 pairs. The spread leaves a repeatable cold gain unproven.
[Cold runs without state audit](cold.json) · [Paired analysis](cold-summary.json).

A larger existing candidate is the private worker that replaced 909
serial checks in the `compile` closure. Its earlier launch stages
105.92 MB in about 19.9 ms. Moving mapping and commitment ahead of
that cut can recover some of that setup cost. The larger byte copy
and receipt still have to fit the scheduling window. A general design
would give bodies immutable dependency inputs and separate their
writable checked rows, so workers can resume on publication without
even the selected snapshot copy. The current prepared image supplies
a lower-overhead launch for comparing those choices.
[Earlier private worker](../private-checker-thread/README.md).

## Reproduce

Start with `receipts-build.c` and `measure-batch.py` from the
[late batch experiment](../checker-body-batches/README.md#reproduce).
Set `$probe` to this report and `$tmp` to scratch storage. Use the same
frozen entry, stdlib, and transfer plans.

```sh
python3 "$probe/build.py" "$tmp/receipts-build.c" \
  "$probe/../private-checker-thread/checkout.c" "$tmp/private-batch.c"
python3 "$probe/pack.py" "$tmp/private-batch.c" "$tmp/packed-batch.c"
python3 "$probe/prime.py" "$tmp/packed-batch.c" "$tmp/primed-batch.c"
python3 "$probe/release.py" "$tmp/primed-batch.c" "$tmp/release-batch.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/release-batch.c" -lm -ldl -o "$tmp/goosew-release"
python3 "$probe/runner.py" "$tmp/measure-batch.py" "$tmp/measure.py"
```

The C hash prefixes are `e76e3b667e78`, `eb6a2972133b`,
`c605c0cc3ebe`, and `fdebab317843`. Set `GOOSE_ENGINE_BATCH_FILE` to `batch-three.txt` and
`GOOSE_ENGINE_BATCH_RECEIPTS=1`. Run `measure.py` with the executable,
frozen entry, frozen stdlib and report on CPUs 0–7. Set
`--target 1038700` and `--transfer-plan <manifest>` from the previous
experiment. IR dumps are about 484 MiB, so place `TMPDIR` on local
disk for the IR matrix.

- Use `--cut k1038700` to collect the page trace. Run `plan.py` with
  `--complete` and the compressed trace to produce the region plan.
  The included plans cover the corresponding parser and output modes.
- Use `--cut o1038700 --cut j1038700 --audit-specializations` and
  `--thread-plan <plan>` for the direct sparse output check. Use
  `missing-nodes.txt` for the fault injection and add `--cut w1038700`
  to check the packed fallback.
- For phase and cold timing use `--cut o1038700 --cut q1038700
  --cut j1038700 --cut w1038700 --cut n1038700 --thread-plan
  keep-complete.txt --observe --phase-stats --audit-specializations
  --rounds 7`. Pass the timing JSON to `paired.py`. The `q`, `j`, `w`
  and `n` cuts stop the worker after both receipts are published.
- Use `--cut o1038700 --cut n1038700 --cut g1038700` with the release
  executable to compare synchronous and asynchronous release. Add
  `--audit-specializations` for the output proof. The cold series uses
  `--phase-stats --observe --rounds 13` without the audit.
