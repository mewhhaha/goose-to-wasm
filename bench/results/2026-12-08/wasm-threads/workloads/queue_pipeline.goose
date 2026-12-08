// Frozen unmodified Goose workload: typed-queue structured packet serialization & IPC throughput.
// Sends 5,000 region-owned ~1 KiB packets (frame-owner struct with resizable i64[>..] tail)
// through typed queues to N workers and collects 5,000 ~1 KiB replies (10,000 transfers, ~10 MiB moved).

struct Packet {
    id: i64,
    seq: i64,
    payload: i64[>..],
}

struct Reply {
    id: i64,
    checksum: i64,
    echo: i64[>..],
}

thread_fn worker() {
    while true {
        let pkt = qget<Packet>();
        if pkt.id < 0 {
            return;
        }
        var out: i64[>..] = [];
        var sum: i64 = pkt.seq;
        var i: i64 = 0;
        while i < pkt.payload.len {
            let v = (pkt.payload[i] * 3 + pkt.id) ^ (i * 17);
            out.push(v);
            sum += v & 1023;
            i += 1;
        }
        qput(Reply { id: pkt.id, checksum: sum, echo: copy(out) });
    }
}

fn main() {
    let n = hardware_threads();
    let count: i64 = 5000;
    let words: i64 = 128;

    var handles: i64[>..] = [];
    for _ in 0..n {
        handles.push(thread_spawn(worker));
    }

    var template: i64[>..] = [];
    for j in 0..words {
        template.push(j * 7 + 11);
    }

    for i in 0..count {
        qput(Packet { id: i, seq: i & 15, payload: copy(template) });
    }
    for _ in 0..n {
        qput(Packet { id: -1, seq: 0, payload: [] });
    }

    var total: i64 = 0;
    for _ in 0..count {
        let r = qget<Reply>();
        total += r.checksum + r.echo[0] + r.echo[r.echo.len - 1];
    }
    for h in handles {
        thread_wait(h);
    }
    print("threads=", n, " packets=", count, " total=", total);
}
