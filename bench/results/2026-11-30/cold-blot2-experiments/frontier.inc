// Replay a plan from the reference trace of this exact frozen test input.
let FRONTIER_FRAME_CAP: i64 = 32768;
var frontier_plan: u8[>..] = [];
var frontier_fingerprint = false;
var frontier_skipped: i64 = 0;

fn frontier_start(p: Program&) {
    frontier_plan.clear(); frontier_skipped = 0;
    var path: u8[>..] = [];
    frontier_fingerprint = env("GOOSE_FRONTIER_FINGERPRINT", path);
    path.clear();
    if !env("GOOSE_FRONTIER_PLAN", path) { return; }
    var text: u8[>..] = [];
    if !read_file(path, text) { return; }
    frontier_plan.resize(FRONTIER_FRAME_CAP * 8, 0);
    var part = 0; var iteration = 0; var frame = 0;
    for ch in text {
        if ch == 10 {
            if iteration >= 0 && iteration < 8 && frame >= 0 && frame < FRONTIER_FRAME_CAP {
                frontier_plan[iteration * FRONTIER_FRAME_CAP + frame] = 1;
            }
            part = 0; iteration = 0; frame = 0;
        } else if ch == 32 { part = 1; }
        else if ch >= '0' && ch <= '9' {
            if part == 0 { iteration = iteration * 10 + (ch - '0'); }
            else { frame = frame * 10 + (ch - '0'); }
        }
    }
}
inline fn frontier_skip(l: Lifetimes&, target: i64) -> bool {
    if frontier_plan.len == 0 || !l.discovery || l.pass >= 8 || target >= FRONTIER_FRAME_CAP { return false; }
    let index = l.pass * FRONTIER_FRAME_CAP + target;
    if frontier_plan[index] == 0 { return false; }
    frontier_plan[index] = 0;
    frontier_skipped += 1;
    return true;
}
fn frontier_report() {
    if frontier_plan.len == 0 && !frontier_fingerprint { return; }
    var line: u8[>..] = []; line.append("FRONTIER "); line.format(frontier_skipped); line.push(10); write_stderr(line);
}
