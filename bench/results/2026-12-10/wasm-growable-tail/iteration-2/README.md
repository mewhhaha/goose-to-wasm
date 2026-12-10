# Multi-input profiles for a single growable tail

With a 256 MiB budget and the same three training inputs, revised #18 compiled two previously failing programs on V8, interpreted wtime, and wtime-aot. Main's existing profiled layout compiled both too. Revised #18 used 82–83% less grown Wasm memory on V8. All successful outputs matched the native compiler byte for byte.

## Self-hosted compiler

The guest was the same frozen Wasm64 compiler in each run, with 949 regions. Training ran on Wasmtime with a 64 GiB logical maximum. The single-input profile came from compiling `squares`. The combined profile kept the largest observation per region from `squares`, `functions`, and `life`. Both versions of #18 and main's profiled mode received identical combined peaks. Concatenating the three individual profiles in either order also produced the same revised module.

| Layout and training | squares | sieve | sorting | maze |
| --- | ---: | ---: | ---: | ---: |
| Main, equal fixed regions | 190.44 | Failed | Failed | Failed |
| Main, combined profile | 223.44 | 222.94 | 223.44 | Failed |
| Previous #18, squares only | 4.88 | Failed | Failed | Failed |
| Revised #18, squares only | 4.88 | Failed | Failed | Failed |
| Previous #18, combined profile | 11.69 | Failed | Failed | Failed |
| Revised #18, combined profile | 37.94 | 37.94 | 40.94 | Failed |

Cells show grown linear memory in MiB on V8. All three runners agreed on completion. Host RSS was outside the measurement. The broader profile costs 26.25 MiB on the small training input relative to previous #18 with that same profile.

The old layout capped each secondary region at 282,008 bytes, even with ample room elsewhere. Compiling `sieve` uses 446,464 bytes in region 594. The new planner assigns space to the observed secondary peaks together, retaining headroom when the budget allows. Layout is fixed at compile time. Addresses stay stable, one region can grow into the unused end of memory, and the guest needs no heap allocator.

`maze` was an additional unseen input. After all layouts failed, a roomy run produced the correct output and showed 827,392 bytes in region 595, unused in all three training runs. The new layout allowed roughly 21 KiB there. An architectural alternative would give another region independent room to grow. That requires more compiler and host work to preserve references and would need its own benchmark.

## Compiler execution time

Median guest milliseconds over four alternating runs per layout. Each timed output matched the native reference. The timer measures guest entry through return, excluding host startup and Wasm compilation.

| Input | Layout | V8 | wtime | wtime-aot |
| --- | --- | ---: | ---: | ---: |
| sieve | Main, combined profile | 207.0 | 1528.8 | 19.7 |
| sieve | Revised #18, combined profile | 214.7 | 1500.5 | 29.5 |
| sorting | Main, combined profile | 562.3 | 3820.4 | 64.2 |
| sorting | Revised #18, combined profile | 573.9 | 3855.5 | 74.0 |

Revised #18 used less memory on both holdouts. Main’s profiled layout had lower median times on V8 and wtime-aot for both. Interpreted wtime split the two cases.

## Original 16 MiB array workload

Across 480 executions at both pointer widths and on all three engines, all 192 successes matched the roomy reference. Previous and revised #18 completed exactly the same inputs. With one small training sample, both could grow A to 12 MiB and both exhausted B at 2 MiB. Equal fixed regions handled the 2 MiB B case. Revised #18 used one extra 64 KiB page on the A cases and two extra pages on the live-reference workload.

The median wasm32 guest time for the 12 MiB A input moved from 4.03 to 4.05 ms on V8, 5.27 to 5.28 ms on wtime, and 6.35 to 6.24 ms on wtime-aot. Four alternated samples per layout support a capacity comparison. They show no consistent speed gain.

## Qualification

The default configuration reached a bootstrap fixed point, passed 54 native checks and the unit suite (244 run, 12 skipped), and produced zero differences in 10,721 comparisons against main. A separate two-large-region regression passed at both widths and reproduced exhaustion on previous #18. It also checked that rearranging duplicate profile entries produces byte-identical Wasm.

With the previous iteration's 100 MiB synthetic weight per region, the opt-in layout ran 4,779 Direct Wasm contracts at each width with only the recorded two wasm32 and six memory64 gaps. A second sensitivity run with a synthetic 16 KiB weight per region produced 56 additional failures at each width. Previous and revised #18 failed exactly the same rows. Such a small uniform profile understates demand on those programs.

## Reproduction

Use main at `9131042`, previous #18 at `34753eb`, and this revision. The compiler host used Node 26.13.1 (V8 14.6), wtime and wtime-aot on a Ryzen 7 7800X3D. The results include binary, source, module and output hashes. The compiler capacity run and compiler timing used CPU 4. The array benchmark used CPU 7.

```sh
mkdir -p build/frozen-main
git archive 9131042 selfhost native stdlib examples | tar -x -C build/frozen-main
bench=bench/results/2026-12-10/wasm-growable-tail
taskset -c 4 python3 "$bench/compiler_holdouts.py" --baseline "$MAIN" --previous "$PREVIOUS" \
  --candidate "$CANDIDATE" --node "$NODE" --wtime "$WTIME" --wtime-aot "$AOT" \
  --wasmtime "$WASMTIME_HOST" --frozen-main build/frozen-main --output build/tail-compiler
taskset -c 7 python3 "$bench/measure.py" --baseline "$MAIN" --previous "$PREVIOUS" \
  --candidate "$CANDIDATE" --node "$NODE" --wtime "$WTIME" --wtime-aot "$AOT" \
  --output build/tail-arrays
```

[Compiler results](compiler.json) · [Guest times in nanoseconds](timings.json) · [Array results](arrays.json) · [Roomy maze profile](maze.profile) · [Qualification](qualification.json)
