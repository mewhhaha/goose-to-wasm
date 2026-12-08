// Frozen unmodified Goose workload: parallel Mandelbrot tiles + per-tile private growable scratch.
// Uses only standard upstream Goose concurrency: hardware_threads, thread_spawn, thread_wait, qput, qget.

struct Job {
    start_y: i64,
    end_y: i64,
    size: i64,
    max_iter: i64,
    scratch_words: i64,
}

struct Result {
    start_y: i64,
    checksum: i64,
    scratch_sum: i64,
}

thread_fn worker() {
    while true {
        let job = qget<Job>();
        if job.size == 0 {
            return;
        }
        // Per-tile private growable allocation inside the worker's independent linear memory.
        var scratch: i64[>..] = [];
        var i: i64 = 0;
        while i < job.scratch_words {
            scratch.push((i * 131 + job.start_y) & 1023);
            i += 1;
        }
        var ssum: i64 = 0;
        if job.scratch_words > 0 {
            ssum = scratch[0] + scratch[job.scratch_words - 1];
        }

        let size = job.size;
        let max_iter = job.max_iter;
        let inv = 1.0 / (size as f64);
        var sum: i64 = 0;
        var y = job.start_y;
        while y < job.end_y {
            let ci = 2.0 * (y as f64) * inv - 1.0;
            var x: i64 = 0;
            while x < size {
                let cr = 2.0 * (x as f64) * inv - 1.5;
                var zr = 0.0;
                var zi = 0.0;
                var it: i64 = 0;
                while it < max_iter {
                    let zr2 = zr * zr;
                    let zi2 = zi * zi;
                    if zr2 + zi2 > 4.0 {
                        break;
                    }
                    zi = 2.0 * zr * zi + ci;
                    zr = zr2 - zi2 + cr;
                    it += 1;
                }
                sum += it;
                x += 1;
            }
            y += 1;
        }
        qput(Result { start_y: job.start_y, checksum: sum, scratch_sum: ssum });
    }
}

fn main() {
    let nthreads = hardware_threads();
    let size: i64 = 1536;
    let max_iter: i64 = 300;
    let tiles: i64 = 64;
    let rows_per_tile = size / tiles;
    // 524,288 i64s = 4 MiB private growable allocation per tile.
    let scratch_words: i64 = 524288;

    var handles: i64[>..] = [];
    var w: i64 = 0;
    while w < nthreads {
        handles.push(thread_spawn(worker));
        w += 1;
    }

    var t: i64 = 0;
    while t < tiles {
        let sy = t * rows_per_tile;
        qput(Job { start_y: sy, end_y: sy + rows_per_tile, size: size, max_iter: max_iter, scratch_words: scratch_words });
        t += 1;
    }
    w = 0;
    while w < nthreads {
        qput(Job { start_y: 0, end_y: 0, size: 0, max_iter: 0, scratch_words: 0 });
        w += 1;
    }

    var total: i64 = 0;
    var total_scratch: i64 = 0;
    t = 0;
    while t < tiles {
        let res = qget<Result>();
        total += res.checksum;
        total_scratch += res.scratch_sum;
        t += 1;
    }

    w = 0;
    while w < nthreads {
        thread_wait(handles[w]);
        w += 1;
    }

    print("threads=", nthreads, " checksum=", total, " scratch=", total_scratch);
}
