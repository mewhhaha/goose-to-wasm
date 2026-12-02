# Schedule three Blot2 member checks on a retained worker

The worker can reproduce a sequence of checks from the active
`expressionValue` call. Starting later bodies by themselves lets some
finish ahead of the ordered checker but changes which specializations
they create. The only installed member result in this experiment is
the existing `lambdaExpression` result.

The inputs and four live checker installs are those of the
[ordered member experiment](../member-ordered-install/README.md).
The three sibling bodies accounted for a median 11.22 ms of gross
ordered checking in its traces. This probe uses direct Wasm64 `-O0`
on the frozen Blot2 sources and eight CPUs of the Ryzen 7 7800X3D.
It measures private worker completion relative to the original
ordered body entry. The deadline leaves out packet validation and
installation.

## Scheduling and dependencies

| Worker launch and work | Body | Worker completion relative to demand | Ordered and worker specialization counts | Keys equal |
| --- | --- | ---: | ---: | --- |
| After `effectHeaders`, siblings, fixed 50 ms receipt wait | Application | 38.1 ms late | 58 / 102 | No |
| At `expressionValue` entry, full call, fixed wait | Application | 105.6 ms late | 58 / 58 | Yes |
| At `expressionValue` entry, full call, ready receipts only | Application | 5.6 ms late | 58 / 58 | Yes |
| Same ready-only run | Case | 8.5 ms late | 24 / 24 | No |
| Same ready-only run | Block | 3.9 ms late | 9 / 9 | Yes |
| At `expressionValue` entry, isolated case, ready receipts only | Case | 1.2 ms early | 24 / 38 | No |
| At `expressionValue` entry, isolated block, ready receipts only | Block | 3.4 ms early | 9 / 55 | No |

These are individual eight-job runs. The 50 ms policy sometimes pays
the entire timeout twice before the selected body ends. In the
ready-only isolated block run, the worker starts with an active
`expression` ancestor and no receipt at its first backedge. It enters
more deferred checks, including `shorthand`, and checks 192 frames
where ordered checking reaches 70. After the later `lambdaExpression`
cut, the isolated block still checks 142 frames and creates 33
specializations. In the similarly launched isolated case, the entering
checker lacks the timeline of earlier specializations. Its first key
diverges at slot 1 and it creates 26 instead of 24. Across three
rotating rounds at that later cut, neither isolated body matched
its keys. The batch starting with application matched the full
application and block keys in all three rounds. [Trace data](traces.tar.gz).

## Preserve active state at the exact call

The mirrored first worker and the later private worker can coexist.
The later fork is allowed only after the parent has restored the
inherited mappings and released the page images. From the exact
`expressionValue` entry, the worker then runs the full call on its
inherited stack. With the broker tracing requests and leaving that
state intact, it matches all 120 specialization keys and each of the
four selected children's keys in all three rounds. With ready receipt
imports enabled at the same launch point, application and block
still match in all three rounds. Case and the complete call diverge
in all three. The first case difference in the initial ready-only
run is a binding hash at slot 3, with all 24 declaration keys in
order. The hash includes local declaration and type identifiers,
which by itself cannot distinguish a relocation from a semantic
change. [Binding hash implementation](../../../../../selfhost/checker.goose).

Mirrored exact-state checking records one repeat where block has
matching keys ahead of its demand. No body reaches that condition
consistently. The three rotating rounds above ran under CPU contention.
Use them for reproduction and correctness, with the individual
low-contention timings as scheduling examples. This study does not
compare cold wall time.

## Verify the existing live installer

The second arm uses the earlier `effectHeaders` cut and restricts
blocking for receipts to work inside `lambdaExpression`. The same
worker continues through the three later siblings and records their
private results. All six checked IR and direct Wasm64 checks at
1, 4 and 8 jobs match the pinned output and warnings. Every build
installs the four previous packets and the existing lambda packet,
and matches the lambda's 13 specialization keys. The six other
output checks on the mirrored exact-entry arm also match their
reference outputs and preserve the original four installs.
[Live install proof](lambda-install-summary.json) · [Other runs](summary.json).

## Implications for parallel checking

A narrow improvement is to preserve a worker's inherited active
state once it starts from the actual call boundary. Recording the
broker requests without importing later summaries eliminated
observed key divergence in the complete `expressionValue` call.
This is a small control change. With the exact cut, the worker still
duplicates the ordered work and a separate process fork costs about
2 ms in the initial samples. A selective wait at the earlier cut
protects the existing live lambda install, whose cold speedup is
still unproven.

A larger change would partition read-only expression work from the
effects and allocations the current checker publishes while it
visits each body. A worker could emit a partial result with
explicit dependencies on the active callee's effects and the
specializations it uses. The ordered checker could resolve and
validate those dependencies while it assigns canonical IDs. That
would require an explicit representation for unfinished body work
and its inputs. To measure it, compare how much checking can begin
before the earlier sibling returns and how much survives validation.
The 11.22 ms observed for these siblings is an upper bound before
worker startup and adoption. A cold win at the scale of the
[earlier measured regression](../member-ordered-install/README.md#measure-local-and-cold-cost)
needs a larger partition or a cheaper first-worker path.

## Reproduce

Start with `install.c`, the generated runner, node plan and launcher
from the [ordered installer reproduction](../member-ordered-install/README.md#reproduce).
Set `study` to this directory and `tmp` to the launcher's scratch
directory.

```sh
python3 "$study/build.py" "$tmp/install.c" "$tmp/batch.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/batch.c" -lm -ldl -o "$tmp/goosew-dispatch-member-batch-v2"
export GOOSE_DISPATCH_BINARY=goosew-dispatch-member-batch-v2
export GOOSE_DISPATCH_RUNNER="$tmp/measure-member-install.py"
GOOSE_FIRST_MEMBER_BATCH_MIRROR=1 GOOSE_FIRST_MEMBER_BROKER=trace \
    bash "$study/run.sh" "$launcher" "$node_plan" trace value-entry expression \
        --only-jobs 8 --output-kind wasm
python3 "$study/measure.py" "$tmp/trace.json"
```

The existing launcher resolves the frozen inputs and puts the JSON
and compressed trace in its scratch directory. With `headers siblings`, set
`GOOSE_FIRST_MEMBER_BROKER=50` and
`GOOSE_FIRST_MEMBER_BATCH_WAIT_LAMBDA=1` for the selective wait,
and the packed transfer flags from the ordered installer for its
live proof. Use `--install` in the analyzer to require that install.
For the isolated bodies use `value-entry` or `post-lambda` with
`case` or `block`. The full suffix uses `post-lambda suffix`.
The fixed-wait and ready-only reports from the first binary use the
same scheduling options. To recover the exact earlier source,
apply [first-pass.patch](first-pass.patch) to a copy of the
final generated C. Both binary digests are recorded in the raw JSON.

The final generated C digest is `4677eaa9099872b01843c8c0891ae7b3d6e6f032df3acfaa7eaa9e08251692de`.
The measured final executable digest is `37f653606e800f7354ecedbb7f31e1fa1e5f8b155977118aabfb0f27134b0eea`.
