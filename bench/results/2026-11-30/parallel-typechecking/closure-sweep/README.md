# Sweep the live installer across Blot2 call boundaries

Of twenty previously profiled launch and demand pairs, the original
installer passed its state comparison at three. All three prepare the
same `compile` closure and replace 909 serial body checks. Widening the
packet limits and fixing two derived indexes opened two more closures.
Both installed native results reproduce checked IR, direct Wasm64 and
warnings at one, four and eight jobs.
[Installation proof](additional-closures-proof.json).

| Ordered call | Serial bodies | Serial check in the trial | Byte-exact installed tables |
|---|---:|---:|---:|
| `collectBatch` | 242 | 12.0 ms | 33 |
| Source pair `548235:548343:549756` | 227 | 6.1 ms | 36 |

The type index is lazy. Its installed length now follows the largest
canonical type ID that either branch indexed. Previously it grew to
cover two additional unindexed types in the `collectBatch` fixture.
The other fixture relocates IDs that participate in 28 specialization
hashes. The installer regenerates those hashes from the installed
bindings and verifies that the original hash can be reconstructed
before changing it. Ordered specialization rows and hash chains then
match the serial check.

| Trial build | Exact state | Worker rejection with serial fallback | Trial disagreement or assertion |
|---|---:|---:|---:|
| Original installer | 3 | 0 | 17 |
| Larger packet and index fixes | 5 | 9 | 6 |
| Eager format index and builtin shape probe | 4 | 3 | 13 |
| Lazy format index and node anchors | 5 | 3 | 12 |

A worker that exits before publishing a packet now leaves the ordered
call to the serial checker. Every fallback in the sweep preserves the
ordinary Wasm64 and warnings. The more aggressive probes move several
rejections beyond packet preparation. Keeping the predecessor's
format index lazy restores the `compile` check that eager rebuilding
disturbed. Binding aliases inferred from compatible node rows move the
first conflict in several cases. The resulting node or table state
still diverges in those larger closures.
[Original](as-built.json), [index fixes](widened.json),
[eager format](extended.json), and [node anchors](anchors.json).

## Largest available serial slice

The prior profile puts the `run` closure at **3,030 bodies and about
92 ms** of serial checking. Its original launch overflows the 8,192-event
tape. With more space it reaches the diagnostic guard. Six later
launches before the same demand also append 47 bytes to the speculative
diagnostic message storage and fall back with identical final output.
[Later launch sweep](larger-later.json).

The original and latest launch both report a recursion error in
`solveObligationsPublic` at `compiler-goose/src/direct/emit.goose:1202`.
The checker reaches the active-function guard in `check_function`.
The ordinary pass completes the same frozen program without an error.
[Worker diagnostic trace](worker-diagnostics.json).

The small additional closures displace too little work to cover the
previously measured cold cost. A near-term path is to defer or supply
the dependency the `run` worker encounters before its ordered check.
That needs a continuation at the actual unresolved check, with the
coordinator able to supply the same binding and effect state. A
longer-term implementation can use that boundary with private
worker allocation ranges to avoid copying a whole checker and to
schedule several closures in the same interval. The 92 ms is measured
serial work, and the saving achievable with either design is open.

## Worker page copies

Nine alternating rounds on the existing 909-body closure tried
non-temporal stores for the pages the worker saves on first writes.
The stores preserve all output checks. Under concurrent host load,
the median paired change against ordinary checking was **+13.2 ms**,
and the change against the same installer using ordinary copies was
**+5.1 ms**. The ordinary-copy installer stays the reference.
[Cold run and proof](stream.json), [selected trace](stream.log.gz).

## Reproduction

Generate the [direct-trace state installer](../native-state-installation/README.md#reproduction).
Run [widen.py](widen.py) on its C, optionally followed by
[extend.py](extend.py) and [anchors.py](anchors.py) on successive
outputs. Compile the resulting C with Clang 23.1.5 at
`-std=gnu11 -O2 -lm -ldl -pthread`.
Run [sweep.py](sweep.py) pinned to CPUs 0–7 with the compiler, frozen
entry, standard library, previous
[measurement helpers](../native-live-ownership/measure.py), evidence
directory containing the two original profiles, and output path.
Use `--anchors` to enable the optional checked-node aliases. For
the proof use `--install`, `--jobs`, `--ir` when appropriate, and
the two newly admitted source pairs specified in the proof file.

For the page-copy experiment run [stream-pages.py](stream-pages.py) on
the earlier direct-trace C independently of the closure changes.
Apply [measure-stream.patch](measure-stream.patch) with
`git apply --unidiff-zero` to a scratch copy of the state harness,
then run it with `--fast --stream --rounds 9`.

Use [worker-diagnostic.py](worker-diagnostic.py) on the anchored C
to reproduce the rejected worker's diagnostic. The diagnostic probe
was built at `-O1` and run on the two source pairs in its result file.
