# Goose workers and host functions

These examples use the [release archive or source checkout](../README.md#install). Run the commands from the directory containing `host/web/`.

## Run the same Wasm module with different thread counts

Save this program as `jobs.goose`. A worker reads a number from the job queue and sends its square to the answer queue. One negative number per worker tells them all to stop.

```goose
// jobs.goose — plain upstream Goose
struct Job { n: i64 }
struct Answer { sq: i64 }

thread_fn worker() {
    while true {
        let job = qget<Job>();
        if job.n < 0 { return; }
        qput(Answer { sq: job.n * job.n });
    }
}

fn main() {
    let n = hardware_threads();
    var handles: i64[>..] = [];
    for _ in 0..n { handles.push(thread_spawn(worker)); }
    for i in 1..101 { qput(Job { n: i }); }
    for _ in 0..n { qput(Job { n: -1 }); }

    var sum: i64 = 0;
    for _ in 1..101 { sum += qget<Answer>().sq; }
    for h in handles { thread_wait(h); }
    print("threads=", n, " sum=", sum);
}
```

Build once with `goosew jobs.goose -O2 -o jobs.wasm`. From a source checkout with Node and WebAssembly JSPI, try both thread counts.

```sh
node scripts/run_wasm.mjs --threads 1 jobs.wasm
node scripts/run_wasm.mjs --threads 4 jobs.wasm
```

Both print `sum=338350`. The host sets the value returned by `hardware_threads()`. The [wtime-aot](../host/wtime-aot/README.md), [wtime](../host/wtime/README.md) and [Wasmtime](../host/rust/README.md) hosts accept the same `--threads 4 jobs.wasm` arguments.

In a browser, serve the module and `host/web/` from the same HTTP origin and run this as a JavaScript module.

```js
import { runGoose } from "./host/web/index.js";

const result = await runGoose("./jobs.wasm", { threads: 4 });
console.log(result.stdout); // threads=4 sum=338350
```

Workers have separate Wasm memories. The [JavaScript host](../host/web/README.md) uses Web Workers and JSPI. It can pass messages through a shared queue where `SharedArrayBuffer` and `Atomics.waitAsync` are available. Otherwise it transfers buffers with `postMessage`. Both transports run the same module. Use `sharedQueue: false` to select transfers explicitly.

For custom hosts see the [Rust](../host/threads.rs) and [JavaScript](../host/web/threads.js) implementations. By default, threaded modules import `hardware_threads`, `thread_spawn`, `thread_wait`, `qput`, `qget`, `qpoll` and `qlimit` from `goose` and export `goose.packet_alloc` and `goose.worker`.

For large growable arrays on Wasm64, try `--wasm-worker-arrays` with the supplied runners. The host copies eligible arrays directly into each worker's private regions, saving two intermediate copies. Arrays smaller than 64 KiB stay in the normal packet. Custom hosts need [two extra imports](TARGET.md#separate-worker-arrays) for this option.

## Call JavaScript from Goose

Save this as `add.goose`. The host calls `compute`, which calls back into `host_add`.

```goose
extern fn host_add(a: i64, b: i64) -> i64;
export fn compute(x: i64) -> i64 { return host_add(x, 7) * 3; }
fn main() {}
```

Build with `goosew add.goose -O2 -o add.wasm`. Supply the imported function under `env`. JavaScript uses `BigInt` for Wasm `i64` values.

```js
import { loadGoose } from "./host/web/index.js";

const program = await loadGoose("./add.wasm", {
  imports: { env: { host_add: (a, b) => a + b } },
});
console.log(program.exports.compute(5n)); // 36n
await program.dispose();
```

## Call the same function from C

Generate a header and a C file with the runtime included.

```sh
goosew add.goose --header add.h --standalone -O2 -o add.c
```

Save the host as `main.c`.

```c
#include "add.h"
#include <inttypes.h>
#include <stdio.h>

int64_t host_add(int64_t a, int64_t b) { return a + b; }

int main(int argc, char **argv) {
    goose_init(argc, argv);
    printf("%" PRId64 "\n", compute(5));
    goose_exit();
    return 0;
}
```

On Linux, build and run with `clang -O2 -fno-strict-aliasing main.c add.c -lm -pthread -o demo && ./demo`. It prints `36`. To share the runtime across several generated files, omit `--standalone` and compile the output of `goosew --emit-runtime runtime.c` once.
