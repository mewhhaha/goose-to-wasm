# Lifetime analysis in Direct Wasm64 self-builds

**The largest repeat cost we isolated was checking entire function bodies again during the first discovery pass.** On Snapshot 97, 1,283 repeat evaluations took 112.1 million instructions, about 10.1% of lifetime analysis. Of those, 1,018 followed a frame marked recursive and took 89.0 million instructions. I would test selective rechecks inside recursive groups first. These figures measure work performed. How much the compiler can safely skip remains open.

## Why recheck fewer bodies?

Discovery computes the lifetime effects of each function in each calling context, called a frame. A recursive call can see a partial result. The checker [repeats a body or reopens a group of mutually dependent frames](../../../../selfhost/checker_lifetimes.goose#L10119) until their results settle. On a subsequent call it [checks whether the frame's dependencies are still valid](../../../../selfhost/checker_lifetimes.goose#L10740).

The [body trace](settle.json) recorded 4,098 evaluations for 2,815 frames covering 1,683 functions. The [independent evaluator trace](visits.json) matched the counts for every function and frame. It also showed exactly one evaluation per frame in final validation.

| First discovery pass | Body evaluations | Exclusive instructions | Evaluations with `own_changed` |
| --- | ---: | ---: | ---: |
| First evaluation of each frame | 2,815 | 240.06 M | 2,804 |
| Immediate retry of one frame | 397 | 32.98 M | 0 |
| Retry at the head of a recursive group | 350 | 21.84 M | 0 |
| Frame entered again through another evaluation | 536 | 57.28 M | 18 |

The probe subtracts nested [body evaluations](../../../../selfhost/checker_lifetimes.goose#L10047) and attributes each retry to the preceding decision for that frame. The recursive subset overlaps the last three rows. Individual counters include a small read and logging cost.

On 1,261 retries neither the frame's own change flag nor the broader group change flag fired. Those retries took 111.1 M instructions. **All 22 exceptions occurred in the parser.** For example, `parse_type_list` and `parse_block` changed their own state. Four others, including `parse_generics`, set only the broader flag, which also tracks revisions, frame creation and other changes. The [trace](settle.json) lists all 22 under `changed_repeats`. These are useful cases to preserve in any experiment. An unchanged result alone cannot justify skipping a check.

## What to try

The [follow-up experiment](../recursive-rechecks/README.md) measures both recursive recheck prototypes below.

* **First, narrow the rechecks.** In a diagnostic build, record the versions of the callee results actually read within a recursive group. Predict when the [existing dependency checks](../../../../selfhost/checker_lifetimes.goose#L9756) plus these versions would allow reuse, and still run every body to test those predictions. Retain the full check for unknown effects, changed stores, aliases, globals, failures and incomplete dependency records. This is a moderate change. Recovering half of the 88.0 M instructions on unchanged recursive retries would remove about 4% of lifetime instructions before bookkeeping.
* **Longer term, maintain a worklist inside each recursive group.** Track reverse dependencies and revisit only readers of changed results until the group settles. This could cover the larger 112.1 M pool of retries if extended to local dependencies. It requires more memory, precise invalidation and careful preservation of diagnostic order. Even eliminating every repeat would account for only 10.1% of lifetime instructions on this input.
* **Smaller independent experiment.** Cache the last array type's local-holder check within a single replay, invalidating it whenever holder liveness, visibility, references or root contents change. This needs less code, but the measured opportunity is only about 1% of lifetime instructions. Keep all per-site effects and diagnostics.

Before keeping any change, [compare analysis fingerprints and outputs](../../../../tests/README.md#qualifying-a-change), including recursive, aliasing and failing inputs. Then compare fresh low-contention pairs on the same frozen build. A [previous Wasm experiment](../../2026-12-12/lifetime-ops/README.md) reduced void evaluator visits by 68% but saved only 0.78% of lifetime instructions.

## Where the checker spends time

The [eight interleaved pairs](measure.json) measure user-mode instructions on the compiler's main thread. Each row is a separate median. Phase IDs match the raw data.

| Phase | IDs | Instructions | Lifetime share |
| --- | --- | ---: | ---: |
| Setup and preparation | 1–4 | 139.93 M | 12.6% |
| First discovery | 11 | 353.39 M | 31.8% |
| Second discovery | 12 | 1.99 M | 0.18% |
| Propagate array shrinks | 6 | 93.24 M | 8.4% |
| Final validation | 9 | 515.36 M | 46.4% |
| Other bookkeeping and finish | 5, 7, 10 | 7.52 M | 0.7% |
| **Lifetime total** | | **1,111.42 M** | **100%** |

Validation is the largest phase. In validation, `life_shrink_array` and `life_replay` together received 19.3% of [cycle samples](cycles.json) and 27.6% of [instruction samples](instructions.json). In first discovery, `life_eval` and `life_eval_void` received 37.7% of cycle samples. Each event used eight runs with varying sample periods. [Branch misses](branch_misses.json) and [cache misses](cache_misses.json) are also available. Sampling can attribute an event to a nearby instruction. The rankings are best interpreted at function level.

The [plain shrink trace](shrink.json) recorded 129,039 effects during replay. The same nonempty mapped place set and array type repeated 97,439 times within a caller frame, but only 928 times within a call site. Existing [proof checks](../../../../selfhost/checker_lifetimes.goose#L7018) already handle many repeats. State can change between calls.

A [shadow lookup](shadow.json) always executed [the local-holder predicate](../../../../selfhost/checker_lifetimes.goose#L7042) and compared answers by replay instance and array type. Of 47,946 checks, 20,209 repeated a type with zero changed answers on this input. After subtracting back-to-back counter reads, those repeats cost about 19.9 M instructions (1.8%). Remembering only the last type covered 10,854 checks and 10.4 M instructions. Both estimates exclude cache maintenance.

The [array-shrink replay study](../shrink-replay/README.md) tests broader reuse of the existing proof and a separate cache for the local-holder check.

## Timing and controls

The [six quiet builds](baseline.json) of the frozen compiler took a median **279.30 ms** (269.68–284.52 ms) on a Ryzen 7 7800X3D, with 1.39 other busy logical CPUs at the median and a cap of two. The [separate upstream Goose v2026.6 build](../compiler-pages/ryzen-upstream.json) took 253.043 s on this host. That gives **906×** and leaves **26.26 ms** to reach 1,000×. The [earlier 12-round release comparison](../snapshot-97/README.md) measured 274.86 ms and 921×. No compiler behavior changed here.

The first [quiet benchmark attempt](busy.json) and [quiet phase comparison](clean.json) timed out before admitting a round. The phase and sampling runs above were ungated. Do not convert their instruction shares directly to quiet elapsed time. The [compiler profile](../v2026.6-8/README.md#compiler-profile) shows how other work overlaps lifetime analysis.

The untouched [Snapshot 97 executable](../snapshot-97/base-boot.json) measured 1,108.02 M lifetime instructions using an external clock hook. The median paired difference for the phase probe was −0.032%. We [rejected an earlier probe](rejected-profile.json) at +11.94% because changing the C filename broke Clang's static function profile keys. All retained probes use `seed.c`. The visits probe changes two function profiles, so use it only for counts. We also discarded a sampling pilot that triggered kernel throttling. The reader rejects unexpected performance records.

## Reproduce

Use the [compile lab](../../../COMPILE_LAB.md) prerequisites, Clang 23.1.5, Linux x86-64 with glibc and access to per-thread hardware events. Run from the repository root at [the profiled revision](https://github.com/mewhhaha/goose-to-wasm/tree/d1677d9e9736e219f5d727f5bc31ee8efbeaa19d) with these scripts available, or the commit adding this report. The scripts target this exact bootstrap seed. Each compiler invocation uses the [frozen inputs](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with the daemon off, automatic jobs and Direct Wasm64 at `-O2`. All measured builds matched Wasm SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`.

```sh
python3 scripts/bootstrap.py --verify --cc clang-23
base=$PWD/build/bin/goosew
profile=bench/results/2026-12-17/lifetime-profile
work=$(mktemp -d)
python3 bench/compile_lab.py bench --compiler "$base" --rounds 6 --wait 120 --out "$work/quiet"
"$profile/build.sh" "$work" "$base"
python3 "$profile/measure.py" "$base" "$work"
for event in cycles instructions branch_misses cache_misses
do
  python3 "$profile/hotspots.py" "$work" "$event"
done
python3 "$profile/count.py" "$work" visits shrink shadow settle
```

The optional `--quiet` argument to `measure.py` writes a separate load-gated comparison. The settlement analysis uses the frame and node traces from `visits`. Keep the JSON reports and remove the disposable build directory after analysis.
