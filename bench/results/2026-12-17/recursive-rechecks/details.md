# Checking both prototypes

## What changed

The [earlier profile](../lifetime-profile/README.md) found 1,283 repeat body evaluations. Of these, 996 followed a recursive frame and left the frame and group change flags clear. They accounted for 88 million instructions. Skipping half of that work would have saved about 4% of lifetime instructions before bookkeeping. A frame that finished unchanged may still have needed a recheck.

* [Version tracking](version.patch) snapshots the first read of a still-active callee. It checks the activation, dependency stamp, summary and stored versions, assumptions and returned value when that frame finishes. It allows a direct recursive call to settle immediately if the snapshot still matches, the existing input guards pass and there are no other pending group members. The prototype also checks local reads and roots reachable from parameters because new recursion can affect which references escape.
* [The worklist](work.patch) builds on the first patch. It records reverse call edges when a recursive group closes. Frames with changed or unverified inputs enter a queue. Propagating through reverse edges identifies additional callers to recheck. The existing evaluation order supplies the argument maps and keeps diagnostics in source order. The queue controls invalidation. It never evaluates a function out of its calling context.

Both prototypes target discovery with separate shrink propagation. They leave the independent validation traversal in place. The patches are experiments. In particular, reusing a member of a recursive group before its caller finishes needs a stronger correctness argument across possible alias, store and recursion changes.

## Correctness evidence

The [baseline](base.txt), [version](version.txt) and [worklist](work.txt) traces use the [logical fingerprint helper](../../2026-12-12/stage-speed/fingerprints.py) and [structural hashes](../../2026-11-19/lifetime-store-delivery/tools/fingerprint.inc) with [updated hooks](instrument.py). The traces match on each of the 22 state-changing parser retries, in order. All three builds completed two discovery passes, recorded 16,962 summaries and 32,149 checked effects, and reached revision 41,987. The structural hashes of the roots, cells, frame contents, ordered effects, exits and exported provenance matched. Final validation included all frames and found no broken exit links.

The raw logical hashes differ. Skipping work changes activation counts, frame activation numbers and temporary item allocation. The worklist also changed the last caller stored in the frame table during discovery. We recorded that field separately as `parents` after the original combined frame hash differed. The [checker sets it on entry](../../../../selfhost/checker_lifetimes.goose#L9942), and the parent hash matched again after validation. These checks cover the sampled inputs. They do not establish equivalence for all programs.

The [fixture results](contracts.json.gz) compare all 260 contract sources containing `recursive fn `. The diagnostic builds bypassed the 32,768-node size threshold for separate shrink propagation to exercise the prototypes on small inputs. Class selection in Snapshot 97 no longer uses the old `LIFE_CONCRETE_FRAMES` constant. Status, diagnostics and Wasm bytes agreed on all 260 cases, including 247 successful compilations and 13 rejections. All 252 cases that produced state traces matched, including parent hashes. The short prototype saved evaluations on 10 inputs and the worklist on 11. The remaining cases provide limited evidence for either shortcut.

## Reproduce

Use the [compile lab prerequisites](../../../COMPILE_LAB.md), Clang 23.1.5 and matching llvm-profdata on Linux x86-64. Start at the commit adding this report. The source and compiler inputs match [the profiled revision](https://github.com/mewhhaha/goose-to-wasm/tree/ca350bdbae00725345656b3cb37a0a2381bfd778). Run from the checkout root with a new work directory outside the checkout.

```sh
python3 scripts/bootstrap.py --verify --cc clang-23
profile=bench/results/2026-12-17/recursive-rechecks
"$profile/replay.sh" /tmp/goose-recursive-rechecks "$PWD/build/bin/goosew"
```

[The driver](replay.sh) prepares disposable copies and applies the version patch first, then the worklist patch to a second copy. [The build script](build.sh) regenerates each seed, trains a separate Clang profile with atomic counters using the repository's packaging recipe, and checks that the optimized compiler regenerates its own C exactly. The timing runs use the optimized executables. Separate diagnostic builds collect fingerprints and [queue counts](queue.py). Keep the JSON reports and traces and remove the temporary directory after verification.

[The measurement script](measure.py) rotates all six orders of the three compilers. It uses [the frozen compiler source](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) in fresh processes with the daemon off, automatic jobs and Direct Wasm64 at `-O2`. Every run checks the output against Wasm SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`. The [clock hook](../lifetime-profile/control.c) checks its boundaries against the compiler's reported lifetime interval. Phase counts include only the calling thread. Whole-build counts include workers and use uninstrumented executables. Warmups are separate. Positive paired reductions in the JSON mean less work or time.

[Version build hashes](version-build.txt) and [worklist build hashes](work-build.txt) pin the seeds, profiles and binaries. The initial worklist wrapper changed on disk while Clang was running. The shell misread a command after linking. We reran the C regeneration and comparison directly with the linked binary and verified all three hashes. The archived wrapper uses the same training recipe from a private copy of the repository script. The [version](stress-version.txt) and [worklist](stress-work.txt) builds also passed the [large-input comparisons](../snapshot-97/stress.py) for ordinary, checked and invalid recursive array indexing with two jobs and automatic jobs.
