// Only the optional emission instance enables this path. Each thread_fn has
// private globals. The parent keeps the default for any serial retry.
var cg_pipeline_allowed = false;
var cg_finalized: i64 = 0;
let CG_BODY_BATCH: i64 = 32;

struct CgBodyJob {
    params: i64 = -1, count: i64 = 0, prelude: i64 = 0, no_regions: bool = false,
    locals_end: i64 = 0, events_end: i64 = 0, data: u8[>..] = []
}
struct CgBodyReply { count: i64, data: u8[>..] }

fn cg_send_body(s: CgEmitScratch&, params: i64, count: i64, prelude: i64, no_regions: bool) {
    var job = CgBodyJob { params: params, count: count, prelude: prelude, no_regions: no_regions };
    job.data.append(s.locals.to_bytes()); job.locals_end = job.data.len;
    job.data.append(s.events.to_bytes()); job.events_end = job.data.len;
    job.data.append(s.code);
    assert(qput(job));
}

// One FIFO in each direction preserves definition order. Limit outstanding
// work to two batches. A contained failure on either side must not strand
// the peer in a blocking qget. A timeout discards speculative emission.
fn cg_receive_bodies(bodies: u8[>..]&, expected: i64) {
    let reply, got = qget<CgBodyReply>(5000);
    assert(got && reply.count == expected);
    bodies.append(reply.data);
}

thread_fn cg_finalize_bodies(batch: i64) {
    var output: u8[>..] = []; var body: u8[>..] = []; var fixes: CgFixup[>..] = [];
    var rw_first: i32[>..] = []; var rw_last: i32[>..] = [];
    var rw_written: i32[>..] = []; var rw_arm: i32[>..] = []; var rw_stamp: i32[>..] = []; var rw_loop_end: i32[>..] = [];
    var rw_frames: WbFrame[>..] = []; var rw_undo: i32[>..] = []; var rw_covers: i32[>..] = []; var rw_active_loops: i32[>..] = [];
    var rw_head: i32[>..] = []; var rw_next: i32[>..] = []; var rw_kinds: i64[>..] = [];
    var rw_ends: i32[>..] = []; var rw_reads: i32[>..] = []; var rw_action: u8[>..] = [];
    var reuse = WbReuseScratch {
        first: rw_first, last: rw_last, written: rw_written, arm: rw_arm, stamp: rw_stamp,
        loop_end: rw_loop_end, frames: rw_frames, undo: rw_undo, covers: rw_covers, active_loops: rw_active_loops,
        head: rw_head, next: rw_next, kinds: rw_kinds, ends: rw_ends, reads: rw_reads, action: rw_action,
    };
    var n = 0;
    while true {
        let job, got = qget<CgBodyJob>(5000);
        assert(got);
        if job.params < 0 { break; }
        var locals, ok1 = from_bytes<i64[>..]>(job.data[..job.locals_end]);
        var events, ok2 = from_bytes<WbEvent[>..]>(job.data[job.locals_end..job.events_end]);
        assert(ok1 && ok2);
        var code: u8[>..] = []; code.append(job.data[job.events_end..]);
        body.clear();
        wb_reuse_body(body, locals, code, job.params, events, job.count, job.prelude, job.no_regions, reuse, fixes[..]);
        wb_u(output, body.len); wb_raw(output, body);
        n += 1;
        if n == batch {
            assert(qput(CgBodyReply { count: n, data: copy(output) }));
            output.clear(); n = 0;
        }
    }
    if n > 0 { assert(qput(CgBodyReply { count: n, data: copy(output) })); }
}
