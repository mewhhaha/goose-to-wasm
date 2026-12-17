# Array-shrink replay during final validation

For the follow-up release decision, see the [clean timing run](../shrink-qualification/README.md) and [Snapshot 98 qualification](../../../../selfhost/results/2026-12-17/snapshot-98/README.md).

**Reusing two existing safety checks cut lifetime instructions by 3.61% and whole-build instructions by 0.79%.** The combined prototype retired fewer instructions in all 12 comparisons against Snapshot 97. It finished sooner in seven. The host was too busy to establish an elapsed-time gain. This experiment preceded release qualification.

## What repeated

The checker replays a callee's effects at its caller. For an array shrink it maps the affected storage into the caller, checks the references that might point into the array and records what the caller must report to its callers.

The [earlier profile](../lifetime-profile/README.md) counted 129,039 plain shrink effects. Mapping 46 of them produced an empty set. The [new trace](trace.json) follows the other 128,993 through 9,339 replay invocations on the same frozen self-build.

| First decision in the existing shortcut | Effects | Trace code |
| --- | ---: | ---: |
| Reuse an existing proof immediately | 48,933 | 7 |
| No matching place, type and frame in the slot | 37,379 | 2 |
| Reject a global or reusable symbol | 17,595 | 6 |
| Local holders may have gained references | 7,696 | 10 |
| More than one possible storage location | 6,287 | 4 |
| Earlier check covered only some holders | 6,165 | 8 |
| Initial guard failed, including outstanding expression holds | 4,938 | 1 |

**The first opportunity was moving a successful check earlier.** Of the 23,882 global-or-reusable and multiple-location cases, 23,408 already returned from a later cache lookup. They still paid for filtering locations and re-offering effects. The other 474 reached the no-future-use return. Just 928 mapped place/type pairs repeated within a call site in the [original trace](../lifetime-profile/shrink.json), so deduplicating each call would miss most of the work.

The [first prototype](proof.patch) keeps the existing activation, holder growth, global, recursion, effect and barrier checks. It checks every possible owner, rejects reusable pools and leaves global collection in parallel workers and persistent islands on the ordinary path. Within the same activation, [recording a global shrink](../../../../selfhost/checker_lifetimes.goose#L6388) already keeps only the first occurrence of each place and type. The [instrumented result](proof.txt) added 17,595 global and 6,287 multiple-location hits, raising immediate returns from 48,933 to **72,815**.

**The second opportunity was checking the same array type against the same live holders.** The [local-holder predicate](../../../../selfhost/checker_lifetimes.goose#L7042) does not take an array location. A positive answer can cover distinct locations of the same type. The [second patch](holders.patch) adds a 64-slot table and checks the frame, type, holder growth, liveness, held references and byte-view state. It preserves per-site diagnostics and the ordered scan on a negative answer. The [diagnostic build](holders.txt) reran all 17,035 predicted hits out of 47,946 calls and found zero changed answers.

## Measured impact

| Compiler | Lifetime instructions | Whole-build instructions | Wall time under load | Faster than baseline |
| --- | ---: | ---: | ---: | ---: |
| Snapshot 97 | 1,117.47 M | 4,565.33 M | 554.50 ms | — |
| Broader proof reuse | 1,090.66 M | 4,547.71 M | 539.94 ms | 6/12 |
| Proof reuse plus holder cache | 1,075.55 M | 4,529.12 M | 551.04 ms | 7/12 |

These are separate medians. Paired reductions compare each candidate with the baseline within the same rotation, then take the median. [Lifetime instructions](lifetime.json) fell by 1.90% and 3.61% respectively. [Whole-build instructions](ungated.json) fell by 0.39% and 0.79%. Adding the holder cache to the first prototype saved a further 0.41% of whole-build instructions in a direct paired comparison.

Median paired elapsed time increased 0.34% for broader proof reuse and fell 3.64% for the combination. Median background occupancy was 13.95, 14.00 and 14.07 logical CPUs respectively on the 16-thread Ryzen 7 7800X3D. The combined build used 0.77% more process CPU time in the paired comparison. The [quiet comparison](quiet.json) admitted zero rounds. All 343 preflight windows over 120 seconds exceeded the limit of two other busy logical CPUs.

The [earlier quiet baseline](../lifetime-profile/README.md#timing-and-controls) needed to save 26.26 ms to reach 1,000× against upstream Goose. Even applying 3.61% proportionally to all 279.30 ms would suggest only about 10 ms. This optimistic illustration assumes linear scaling. Actual time savings remain unknown.

## Recommendation

* **First, qualify the two changes separately.** The proof extension is small and the holder cache adds about 3 KiB of entries when used. Both merit a quiet timing comparison and full qualification before any compiler change. Pay particular attention to global recording, changes in visibility and invalidation during replay.
* **For a larger change, investigate skipping whole sequences of shrink effects.** In shrink-only replays, 33,106 observed effects belonged to groups where every nonempty plain shrink could take the broader shortcut. Only 10,848 had a repeated call signature and matching sampled state as well. That is roughly 8.4% of nonempty plain effects. This is a more expensive experiment because it must account for empty mappings, unseen effects, changes to caller state, barriers and first-occurrence diagnostics. A trace-based prediction should demonstrate enough additional savings before changing the replay loop.

See [correctness checks, limitations and reproduction steps](details.md).
