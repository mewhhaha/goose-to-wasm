// Frozen unmodified Goose workload: barrier-synchronized per-worker private memory growth.
// Every worker grows a private i64[>..] array and holds it live behind a queue barrier until all
// workers finish growing, proving aggregate live memory exceeds a single Wasm instance's cap.

struct Ready { val: i64 }
struct Release { ok: i64 }

thread_fn grow_worker(id: i64, words: i64) {
    var big: i64[>..] = [];
    var i: i64 = 0;
    while i < words {
        big.push(id * 1000003 + i);
        i += 1;
    }
    qput(Ready { val: big[0] + big[words - 1] });
    let _go = qget<Release>();
}

fn main() {
    let n = hardware_threads();
    // 262,144 i64s = 2 MiB final array (~4 MiB peak region footprint per worker).
    // With 8 workers inside a default 16 MiB-max Wasm32 module, live aggregate is ~32 MiB (2x cap).
    let words: i64 = 262144;
    var handles: i64[>..] = [];
    for i in 0..n {
        handles.push(thread_spawn(grow_worker, i + 1, words));
    }
    var sum: i64 = 0;
    for _ in 0..n {
        sum += qget<Ready>().val;
    }
    for _ in 0..n {
        qput(Release { ok: 1 });
    }
    for h in handles {
        thread_wait(h);
    }
    print("workers=", n, " words_each=", words, " sum=", sum);
}
