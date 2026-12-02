# Install the parallel `lambdaExpression` check in order

The ordered compiler now accepts a live check of `lambdaExpression`
from the private worker and skips its own check of that body. Node
294074 is `lambdaExpression` in the frozen Blot2 build. Earlier reports
used an incorrect name for this node. The same compiler's function map
identifies that node and the other member bodies. [Function map](names.json).

The installer checks the captured allocation boundaries and table
preimages. It uses live worker rows with a relocation plan from paired
ordered and worker captures. The packed plan matches inherited rows
by position and aligns selected append sequences by their record
keys. Only source rows used by the installer are transferred. The
ordered compiler keeps the original allocation order and applies the
change at the original call. A missing packet or mismatched preimage
leaves the ordinary body check in control.
[Installer generator](install.py) · [Packed plan](plan.py).

## Size the handoff

The protected-page diagnostic captures 6,973 inherited worker writes
and 7,457 inherited coordinator writes, plus append data. The two
eight-job Wasm captures taken in separate runs are byte-identical.
The worker grows an environment-head index by 1.15 MB. The ordered
body never reads that packet data. Packing only what the receiver
uses also increases the share of the ordered output backed by live
rows.
[Paired captures](captures.tar.gz) · [Table footprint](footprint.json).

| Plan | Worker payload | Ordered bytes from worker and relocation | Fixed ordered bytes |
| --- | ---: | ---: | ---: |
| Full worker footprint | 2,147,333 | 352,743 | 656,990 |
| Packed | 704,967 | 704,967 | 304,766 |

The fixed bytes include index and layout-specific state held in the
capture. The byte counts apply to this frozen plan.
[Packed layout](packed-layout.json).

## Verify the install and fallback

Both packed installers pass all six checked IR and direct Wasm64
checks at 1, 4 and 8 jobs. Each install preserves the four previously
installed checkpoints and all 13 specialization keys in order. The
trace records the live packet and the install, with the three recursive
calls inside the ordered body bypassed.
The zero-wait run declines the late packet. A separate run flips one
byte of the required ordered scalar preimage and declines the packet
even with waiting enabled. Both fallback runs reproduce the pinned
Wasm and warnings.
[Output and specialization checks](summary.json) · [Rejected preimage](member-install-preimage-reject.log.gz).

## Measure local and cold cost

Seven rotating phase rounds use the same Clang 23.1.5 `-O2` executable,
frozen sources and stdlib, and direct Wasm64 `-O0 --jobs 8` on CPUs
0–7 of the Ryzen 7 7800X3D. The observer publishes a packed result
while the ordinary checker still checks that body. The fused variant
checks coordinator preimages before waiting and checks worker rows as
it copies them. All 42 outputs match, and each installation arm
uses the worker in all seven rounds.

| `lambdaExpression` mode | Median worker publication | Median ordered call time | Paired call change vs observer |
| --- | ---: | ---: | ---: |
| Observer, serial check | 0.39 ms | 1.90 ms | — |
| Full payload install | 1.10 ms | 3.07 ms | +1.06 ms |
| Packed install | 0.40 ms | 2.34 ms | +0.25 ms |
| Fused packed install | 0.39 ms | 1.99 ms | −0.05 ms |

The packed plan cuts publication by 0.69 ms at the paired median
against the full payload. The fused installer cuts coordinator
boundary time by a further 0.31 ms at the paired median, with a
resampled interval of 0.04 to 0.56 ms saved. Its difference against
the ordinary body in the observer has an interval spanning both
sides of zero.
[Phase timings](member-install-phase.json) · [Paired analysis](summary.json).

In 13 plain cold rounds, all 52 outputs match and the fused arm
installs the member result in all 13 runs. Its ordered call takes
0.58 ms longer at the paired median than the observer's ordinary
body. Its wall time is 45.80 ms slower than ordinary checking at the
paired median, with a resampled interval of 23.18 to 89.70 ms slower.
The four-checkpoint arm without this observer is already 60.54 ms
slower than ordinary in this series. The fused arm's paired wall
change against that arm is +12.98 ms, with a −30.07 to +75.27 ms
interval. The cold speedup remains unproven.
[Cold timings](member-install-cold.json).

## Size a larger unit of parallel work

More packing at this call could save part of its roughly 0.55 ms
apply time. A larger opportunity is to retain a worker across the
`expressionValue` body and publish results for several sibling calls.
In the three existing serial traces, `applicationExpression`,
`caseExpression`, and `blockExpression` are disjoint direct children
of that frame. They account for a median 11.22 ms together and add
91 specializations in order. One retained worker would amortize
setup across the calls. Its active callee summaries still need to
match what each call reads, and the broader lane needs a live
relocation scheme for specialization and body-local rows. The
11.22 ms is gross observed serial work before those costs.
[Sibling timing analysis](next-bodies.json).

## Reproduce

Generate `broker.c` and `measure-member-cut.py` from the
[dependency broker](../member-dependency-broker/README.md#reproduce).
Set `pilot` to this directory and `prior` to the December 1 parallel
typechecking directory. Keep the same frozen inputs, launcher, node
plan, and dense first worker. Set `tmp` to scratch.

```sh
python3 "$pilot/capture.py" "$tmp/broker.c" "$prior/reverse-writes/write-trace.py" "$tmp/capture.c"
python3 "$pilot/install.py" "$tmp/broker.c" "$prior/check-engine-worker-install/transfer.c" "$tmp/install.c"
python3 "$pilot/runner.py" "$tmp/measure-member-cut.py" "$tmp/measure-member-install.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/install.c" -lm -ldl -o "$tmp/goosew-dispatch-member-install-fused"
tar -xzf "$pilot/captures.tar.gz" -C "$tmp"
python3 "$pilot/plan.py" "$prior/reverse-writes/write-metrics.py" "$tmp/member-8-wasm" "$tmp/packed.plan"
python3 "$prior/check-engine-worker-install/plan.py" "$prior/reverse-writes/write-metrics.py" "$tmp/member-8-wasm" "$tmp/raw.plan"
```

The final C digest is `524d31e8773cc66176e947a72efcbb6b3eb45f3f5ca16f543f6702d0c4e1925c`.
The measured executable digest is `7d6efd6a80dda4e1f6c2a411e370906a3457b6061f4c0b2f3284bffc78c375c2`.
Use the benchmark runner with `--member-install-study phase --member-raw-plan
RAW --member-packed-plan PACKED --phase-stats --rounds 7 --no-proof`. The
plain repeat uses `--member-install-study cold --member-packed-plan PACKED
--rounds 13 --no-proof`. Both use `--member-dense` and the broker's
existing file snapshot and node plan.

For fresh captures, compile `capture.c` with the same flags and set
`GOOSE_FIRST_MEMBER_CAPTURE` to a scratch prefix. Use the broker's
earliest recursive prefix mode and a 150 ms dependency wait to allow
for the recorder's overhead. For output checks, choose `--only install`
and the matching per-job and output capture. Set
`GOOSE_FIRST_MEMBER_TRANSFER_PLAN`, `GOOSE_FIRST_MEMBER_TRANSFER_INSTALL=1`,
`GOOSE_FIRST_MEMBER_TRANSFER_WAIT=10`, and
`GOOSE_FIRST_MEMBER_TRANSFER_FUSED=1` in earliest prefix mode. Use
`GOOSE_FIRST_MEMBER_KEYS=1` for the specialization proof. A wait of zero
exercises the ready-only fallback.
