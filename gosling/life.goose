// The lifetime checks: whether a reference is used after the array that it
// leads into got shorter. Each function is gone through once in the order it
// runs, loops until nothing new comes of it, and leaves a summary for those
// that call it. Functions that call each other go around together.
import trace;

// Where something is, as a way there from a local place, a parameter or a
// global. All elements of an array are one place. X_LOAD: what the reference
// that is kept there leads to, when the function starts.
struct Path {
    up: i32, kind: u8, many: bool, outside: bool, key: i32, type_id: i32, child: i32 = 0, next: i32 = 0,
    held: i32 = -1,           // a set: what the reference that is kept here leads to; -1: as at the start
    cut: i32 = 0, by: i32 = 0,        // when the array here last got shorter, and where in the text
    top: i32 = 0, floor: i32 = 0,     // the same where it went back to the length that it had at `floor`
    leads: i32 = 0,           // to what type, once it got something
    ended: i32 = 0,           // of a local: the path whose `cut` tells when it ended
    met: i32 = 0, node: i32 = -1, name: i32 = -2, root: i32 = 0, checked: i32 = 0, called: bool = false, used: bool = false, listed: bool = false, rooted: bool = false, put: bool = false,
    asked: i32 = 0, meets: bool = false,      // whether it may meet one of the first arrays in `shorter`
}
var paths: Path[>..] = [];
// What a reference can lead to: valid since `born`, or gone since the place
// `gone` in the text.
struct Loan { path: i32, born: i32, gone: i32 }
struct Span { first: i32, count: i32 }
var loans: Loan[>..] = [];
var sets: Span[>..] = [];
var building: i64 = 0;
var now: i32 = 0;
var held_slots: i32[>..] = [];     // -1: never set so far
var met_slots: i32[>..] = [];
var values: i32[>..] = [];         // of the entries of the function: sets
var stamped: i32 = 0;
var coarse_at: i32 = 0;            // the last call of a function with a coarse summary
var would_tell: bool = false; var quiet_round: bool = false;     // the summaries are not complete yet

recursive fn path_to(up: i32, kind: u8, key: i32, written: i32) -> i32 {
    let t = types[written].base;
    if kind == X_PART { if key == 0 { return up; } if paths[up].kind == X_PART { return path_to(paths[up].up, X_PART, paths[up].key + key, t); } }
    if up == 0 && kind == X_GLOBAL && key < global_paths.len { let p = global_paths[key]; if p < paths.len && paths[p].kind == X_GLOBAL && paths[p].key == key { return p; } }
    var c = paths[up].child; while c > 0 { let p: const Path& = paths[c]; if p.kind == kind && p.key == key && (p.type_id == t || kind == X_PART) { return c; } c = p.next; }
    // Types that lead to themselves would go on without end.
    if kind == X_LOAD || kind == X_ELEMENT { var q = up; while q > 0 { if paths[q].kind == kind && paths[q].type_id == t { paths[q].many = true; return q; } q = paths[q].up; } }
    let u = paths[up]; let outside = if up == 0 { kind != X_LOCAL && !(kind == X_GLOBAL && in_first) } else { u.outside };
    paths.push(Path { up: up, kind: kind, many: u.many || kind == X_ITEM || kind == X_ELEMENT, outside: outside, key: key, type_id: t, next: u.child });
    let id = paths.len as i32 - 1; paths[up].child = id;
    if up == 0 && kind == X_GLOBAL { if key >= global_paths.len { global_paths.resize(max(globals.len, key as i64 + 1), 0); } global_paths[key] = id; } return id;
}
var global_paths: i32[>..] = [];
var in_first: bool = false;        // the function that runs before all others

// ---- sets ----------------------------------------------------------------------------

fn start_set() { building = loans.len; }
fn add_loan(path: i32, born: i32, gone: i32) {
    for i in building..loans.len { if loans[i].path == path { if gone != 0 && loans[i].gone == 0 { loans[i].gone = gone; } if born < loans[i].born { loans[i].born = born; } return; } }
    loans.push(Loan { path, born, gone });
}
fn end_set() -> i32 { if loans.len == building { return 0; } sets.push(Span { building as i32, (loans.len - building) as i32 }); return sets.len as i32 - 1; }
fn same_set(a: i32, b: i32) -> bool {
    if a == b { return true; } if a < 0 || b < 0 || sets[a].count != sets[b].count { return false; }
    for i in 0..sets[a].count { let x = loans[sets[a].first + i]; var has = false; for k in 0..sets[b].count { let y = loans[sets[b].first + k]; if y.path == x.path && (y.gone == 0) == (x.gone == 0) { has = true; } } if !has { return false; } }
    return true;
}
// Where in the text the array around it got shorter since, or 0.
var gone_at: i32 = 0;              // when that was, 0 if not known
fn gone_since(l: Loan) -> i32 {
    gone_at = 0; if l.gone != 0 { return l.gone; } var p = l.path;
    while p > 0 { let q: const Path& = paths[p]; if q.kind == X_LOAD { return 0; } if q.ended > 0 && paths[q.ended].cut > l.born { gone_at = paths[q.ended].cut; return -paths[q.ended].by; } if q.kind == X_ELEMENT { let u: const Path& = paths[q.up]; if u.cut > l.born || u.top > l.born && u.floor < l.born { gone_at = max(u.cut, u.top); return u.by; } if rooted.len > 0 { let by = cut_by_call(q.up, q.type_id, l.born); if by != 0 { return by; } } } p = q.up; }
    return 0;
}
// The array has a name: whether a call made it shorter since.
fn cut_by_call(p: i32, element: i32, born: i32) -> i32 {
    if paths[p].name == -2 { var root: i32 = 0; paths[p].name = find_name(p, element, root); paths[p].root = root; } let id = paths[p].name; if id < 0 { return 0; }
    for r in rooted { if r.cut > born && r.root == paths[p].root && has_cut(r.cuts, id) { gone_at = r.cut; return r.by; } } return 0;
}
fn find_name(p: i32, element: i32, root: i32&) -> i32 {
    var q = p; var offset: i32 = 0; if paths[q].kind == X_PART { offset = paths[q].key; q = paths[q].up; } if q == 0 { return -1; }
    let owner = if many_arrays(paths[q].type_id) { -1 - paths[q].type_id } else if paths[q].kind == X_GLOBAL { paths[q].key } else { NOBODY }; if owner == NOBODY { return -1; }
    root = if owner < 0 { q } else { 0 }; return named_id(owner, offset, element);
}
fn add_kept(p: i32, to: i32) {
    let h = paths[p].held;
    if h < 0 { if paths[p].outside { add_loan(path_to(p, X_LOAD, 0, to), 0, 0); } return; }
    for i in sets[h].first..sets[h].first + sets[h].count { let l = loans[i]; if coarse_at > 0 && gone_since(l) != 0 && gone_at < coarse_at { continue; } add_loan(l.path, l.born, l.gone); }
}
// Whether the place already keeps all of the set.
fn has_all(h: i32, set: i32) -> bool {
    for i in sets[set].first..sets[set].first + sets[set].count { let l = loans[i]; var has = false; for k in sets[h].first..sets[h].first + sets[h].count { let o = loans[k]; if o.path == l.path { has = o.born <= l.born && (o.gone != 0 || l.gone == 0); break; } } if !has { return false; } } return true;
}

// ---- what can change, and back again --------------------------------------------------------

// A place's `held` and `cut`, or what variable -1 - id holds.
struct Cell { id: i32, held: i32, cut: i32 = 0, by: i32 = 0, top: i32 = 0, floor: i32 = 0 }
var changes: Cell[>..] = [];
// From ROOTS on: when a call last made the arrays of the set `cuts` shorter that
// belong to the place `root`, or to globals with names if that is 0.
struct Rooted { root: i32, cuts: i32, cut: i32 = 0, by: i32 = 0, met: i32 = 0 }
let ROOTS: i32 = 1 << 30;
var rooted: Rooted[>..] = [];
fn cell(id: i32) -> Cell {
    if id < 0 { return Cell { id, held_slots[-1 - id] }; } if id >= ROOTS { let r: const Rooted& = rooted[id - ROOTS]; return Cell { id, -1, r.cut, r.by }; }
    let p: const Path& = paths[id]; return Cell { id, p.held, p.cut, p.by, p.top, p.floor };
}
fn put_cell(c: Cell) {
    if c.id < 0 { held_slots[-1 - c.id] = c.held; return; } if c.id >= ROOTS { rooted[c.id - ROOTS].cut = c.cut; rooted[c.id - ROOTS].by = c.by; return; }
    paths[c.id].held = c.held; paths[c.id].cut = c.cut; paths[c.id].by = c.by; paths[c.id].top = c.top; paths[c.id].floor = c.floor;
}
var puts: i32[>..] = [];            // places from outside that got something
fn change(c: Cell) { changes.push(cell(c.id)); put_cell(c); }
fn set_held(p: i32, set: i32) { if set > 0 && paths[p].outside && !paths[p].put { paths[p].put = true; puts.push(p); } if paths[p].held != set { var c = cell(p); c.held = set; change(c); } }
fn undo(mark: i64) { while changes.len > mark { put_cell(changes.pop()); } }

struct Way { label_next: i32, first: i32, count: i32, more: i32 = -1 }     // to the end of a block: what changed since its start
var ways: Way[>..] = [];
// Arrays that a loop made shorter before it was left, for all ways out of it.
struct More { first: i32, count: i32, next: i32 }
var mores: More[>..] = [];
var saved: Cell[>..] = [];
struct Open { label: i32, mark: i64, way: i32 = -1, at: i64, ways: i64, saved: i64, mores: i64, rounds: i32 = 0, began: i32, cuts: i32 = 0 }
var opens: Open[>..] = [];

fn once(id: i32) -> bool { if id >= ROOTS { let at = id - ROOTS; if rooted[at].met == stamped { return false; } rooted[at].met = stamped; return true; } if id < 0 { if met_slots[-1 - id] == stamped { return false; } met_slots[-1 - id] = stamped; } else { if paths[id].met == stamped { return false; } paths[id].met = stamped; } return true; }
fn leave_for(o: i64) {
    stamped++; let first = saved.len;
    for i in opens[o].mark..changes.len { let id = changes[i].id; if o == 0 && (id < 0 || id < ROOTS && !paths[id].outside) { continue; } if once(id) { saved.push(cell(id)); } }
    ways.push(Way { opens[o].way, first as i32, (saved.len - first) as i32 }); opens[o].way = ways.len as i32 - 1;
}
fn take_way(w: i32) {
    for i in ways[w].first..ways[w].first + ways[w].count { change(saved[i]); }
    var m = ways[w].more; while m >= 0 { for i in mores[m].first..mores[m].first + mores[m].count { var c = cell(saved[i].id); if saved[i].cut > c.cut { c.cut = saved[i].cut; c.by = saved[i].by; change(c); } } m = mores[m].next; }
}
struct Part2 { first: i32, count: i32, held: i32 }
var seen: Loan[>..] = [];
var found: Part2[>..] = [];
var touched: i32[>..] = [];
// The state where the ways that left for the block's end meet; the state at its
// start is one of them too for a loop. Returns whether that is new to the start.
fn join_ways(o: i64, with_start: bool) -> bool {
    let b = opens[o]; undo(b.mark); shorter_now = 0; var w = b.way; if w < 0 { return false; }
    if !with_start && ways[w].label_next < 0 { take_way(w); return true; }
    stamped++; touched.clear(); seen.clear(); found.clear(); var count = 0;
    while w >= 0 { for i in ways[w].first..ways[w].first + ways[w].count { if once(saved[i].id) { touched.push(saved[i].id); } }
        var m = ways[w].more; while m >= 0 { for i in mores[m].first..mores[m].first + mores[m].count { if once(saved[i].id) { touched.push(saved[i].id); } } m = mores[m].next; } count++; w = ways[w].label_next; }
    // What is declared in a loop does not go on to its next round.
    if with_start { var kept = 0; for id in touched { let here = if id < 0 { held_slots[-1 - id] < 0 } else if id < ROOTS { is_since(id, b.at) } else { false }; if !here { touched[kept] = id; kept++; } } touched.resize(kept); }
    // What each way brings, as far as it is still valid there.
    let mark = changes.len; w = b.way;
    for turn in 0..count + (if with_start { 1 } else { 0 }) {
        if turn < count { take_way(w); w = ways[w].label_next; }
        for id in touched {
            let c = cell(id); let first = seen.len; if c.held > 0 { for i in sets[c.held].first..sets[c.held].first + sets[c.held].count { let l = loans[i]; seen.push(Loan { l.path, l.born, gone_since(l) }); } }
            else if c.held < 0 && id >= 0 && id < ROOTS && paths[id].outside { seen.push(Loan { path_to(id, X_LOAD, 0, kept_type(id)), 0, 0 }); }
            for i in first..seen.len { if seen[i].gone == 0 && !pending(seen[i]) { seen[i].born = now + 1; } } found.push(Part2 { first as i32, (seen.len - first) as i32, c.held });
        }
        // The last time any way made the array shorter counts.
        if turn < count { while changes.len > mark { let before = changes.pop(); let c = cell(before.id); if c.cut > before.cut || c.top > before.top { cuts_seen.push(c); } put_cell(before); } }
    }
    let turns = found.len / max(touched.len, 1); now++; var fresh = false;
    for id, k in touched {
        let before = cell(id); var c = before; var same = true; for t in 0..turns { if found[t * touched.len + k].held != before.held { same = false; } }
        if !same {
            start_set(); for t in 0..turns { let f = found[t * touched.len + k]; for i in f.first..f.first + f.count { add_loan(seen[i].path, seen[i].born, seen[i].gone); } }
            c.held = end_set(); if !same_set(c.held, before.held) { fresh = true; } else if with_start && b.rounds == 0 { renewed.push(before.held); }
        }
        change(c);
    }
    for c in cuts_seen { var n = cell(c.id); if c.cut > n.cut { if n.cut <= b.began { shorter_now++; } n.cut = c.cut; n.by = c.by; change(n); } if c.top > n.top { if n.top <= b.began { shorter_now++; } n.top = c.top; n.floor = c.floor; if n.cut <= c.floor { n.by = c.by; } change(n); } } cuts_seen.clear();
    // What the ways out of the loop still have from before it is from its last round.
    for s in renewed { if late_set(s, b.began) { fresh = true; } } renewed.clear(); return fresh;
}
// What a loop's start had the last time around the loop outside of it. It gets that
// at once then, as it would in the end: else each loop inside another doubles the time.
struct Memo { first: i32, count: i32, began: i32, born: i32 }
var memos: Memo[>..] = []; var memo_cells: Cell[>..] = []; var given_sets: i32[>..] = [];
fn keep_start(o: i64, place: i64) {
    stamped++; let first = memo_cells.len as i32; for i in opens[o].mark..changes.len { let id = changes[i].id; if once(id) { let c = cell(id); if c.top > opens[o].began { memo_cells.resize(first); values[place] = 0; return; } memo_cells.push(c); } }
    memos.push(Memo { first, memo_cells.len as i32 - first, opens[o].began, now }); values[place] = memos.len as i32;
}
fn start_from(m: Memo) {
    let cut = now; now++; given_sets.clear();
    for i in m.first..m.first + m.count {
        let c = memo_cells[i]; let held = if c.id >= ROOTS { 0 } else { cell(c.id).held }; start_set(); if c.id < 0 && held < 0 || c.id >= ROOTS { given_sets.push(held); continue; }
        if held > 0 { for k in sets[held].first..sets[held].first + sets[held].count { let l = loans[k]; let gone = gone_since(l); let born = if gone == 0 && !pending(l) { now } else { l.born }; add_loan(l.path, born, gone); } }
        else if held < 0 { if !paths[c.id].outside { given_sets.push(held); continue; } let l = Loan { path_to(c.id, X_LOAD, 0, kept_type(c.id)), 0, 0 }; let born = if pending(l) { 0 } else { now }; add_loan(l.path, born, 0); }
        if c.held > 0 { for k in sets[c.held].first..sets[c.held].first + sets[c.held].count { let l = loans[k]; add_loan(l.path, if l.born >= m.born { now } else { l.born }, l.gone); } }
        let set = end_set(); given_sets.push(set);
    }
    for s, i in given_sets { let c = memo_cells[m.first + i]; var n = cell(c.id); n.held = s; if c.cut > m.began { n.cut = cut; n.by = c.by; } change(n); }
}
fn is_since(p: i32, at: i64) -> bool { let b = base_of(p); return paths[b].kind == X_LOCAL && paths[b].key >= at; }
var shorter_now: i32 = 0;          // how many arrays the loop of the last meeting makes shorter
var cuts_seen: Cell[>..] = []; var renewed: i32[>..] = [];
fn kept_type(p: i32) -> i32 { if paths[p].leads > 0 { return paths[p].leads; } var c = paths[p].child; while c > 0 { if paths[c].kind == X_LOAD { return paths[c].type_id; } c = paths[c].next; } return paths[p].type_id; }

// ---- summaries --------------------------------------------------------------------------------

struct Node2 { up: i32, kind: u8, key: i32, type_id: i32, hash: i64 }
struct Item { kind: u8, a: i32, b: i32 = 0, c: i32 = 0, before: bool = false }
let I_USE: u8 = 0;         // node a is used
let I_SAME: u8 = 1;        // what place a has is used after b, which can be the same place for the
                           // caller, got something that is gone
let I_PAIR: u8 = 2;        // node a is used after the array b of c got shorter, or if c < 0 those
                           // of the set -1 - c that belong to b
let I_CUT: u8 = 3;         // the array a of c gets shorter
let I_ROOT: u8 = 7;        // a struct with many arrays: what gets shorter there is in `all_cuts`
let I_LINK: u8 = 8;        // a distance leads from node a to node b
let I_KEEP: u8 = 4;        // the place a now keeps the items behind this one
let I_OF: u8 = 5;          // node a, gone since c. `before`: from before its arrays got shorter
let I_RESULT: u8 = 6;      // number a leads to node b, gone since c
struct Summary { nodes: Span = Span { 0, 0 }, items: Span = Span { 0, 0 }, cuts: i32 = 0, hash: i64 = 0, state: i32 = 0, low: i32 = 0, group: i32 = 0, own: bool = false, stale: bool = false, silent: bool = false, coarse: bool = false, carries: u64 = 0 }      // carries: these parameters go with a return from further out
// Above this many nodes a summary only tells of the parameters themselves and
// what gets shorter, so that the time of the checks stays within bounds. What
// else the function keeps or uses then counts as valid.
let MOST_NODES: i64 = 64;
var new_nodes: Node2[>..] = []; var new_items: Item[>..] = [];      // of the function that is gone through
// Whether a reference from before the loop can be one that the loop makes invalid.
fn outlived(l: Loan, began: i32) -> bool { return l.born <= began && l.gone == 0 && (gone_since(l) != 0 || pending(l)); }
fn late_set(s: i32, began: i32) -> bool { if s > 0 { for i in sets[s].first..sets[s].first + sets[s].count { if outlived(loans[i], began) { return true; } } } return false; }
fn matters(o: i64, end: i32, first: i32) -> bool {
    let began = opens[o].began; let at = opens[o].at as! i32;
    for s in held_slots { if late_set(s, began) { return true; } } for p in 1..paths.len { if late_set(paths[p].held, began) { return true; } }
    for i in at..end {
        let e = trace[i]; if e.kind >= X_PART && e.kind <= X_LOAD || e.kind >= X_STORE && e.kind <= X_USE { if e.a < at && late_set(value(first, e.a), began) { return true; } }
        if e.kind == X_SET || e.kind == X_STORE || e.kind == X_COPY { if e.b < at && late_set(value(first, e.b), began) { return true; } }
        if e.kind == X_CALL || e.kind == X_RETURN { for k in e.b..e.b + e.c { if trace_args[k] < at && late_set(value(first, trace_args[k]), began) { return true; } } }
    }
    return false;
}
// The loop needs no second time: what it made shorter is so on every way out of it.
fn give_more(o: i64) {
    let b = opens[o]; stamped++; let first = saved.len;
    for i in b.mark..changes.len { let id = changes[i].id; if id > 0 && once(id) { let c = cell(id); if c.cut > b.began { saved.push(Cell { id, -1, b.began + 1, c.by }); } } }
    if saved.len == first { return; }
    for q in 0..o { var w = opens[q].way; while w >= b.ways { mores.push(More { first as i32, (saved.len - first) as i32, ways[w].more }); ways[w].more = mores.len as i32 - 1; w = ways[w].label_next; } }
}
struct Shorter { path: i32, element: i32 }
var shorter: Shorter[>..] = [];    // arrays from outside that the function makes shorter
struct Pair { a: i32, b: i32, element: i32 }
var pairs: Pair[>..] = []; var sames: Pair[>..] = [];
struct Out { leaf: i32, path: i32, gone: i32, before: bool }
var outs: Out[>..] = [];
var used_paths: i32[>..] = [];
var links_kept: Pair[>..] = [];    // distances between what the caller gives

// Answers of holds_inline, by the two types.
struct Answer { t: i32 = -1, part: i32 = 0, yes: bool = false }
var answers: Answer[1024] = [Answer {}; 1024];
fn can_hold(t: i32, part: i32) -> bool {
    let at = (t * 31 + part) & 1023; if answers[at].t != t || answers[at].part != part { let yes = holds_inline(t, part); answers[at] = Answer { t, part, yes }; } return answers[at].yes;
}
recursive fn holds_inline(t: i32, part: i32) -> bool {
    if types[t].base == part || part == TY_U8 && t < TY_FIRST && all.bytes_viewed { return true; } let c = types[t]; if c.class >= C_FIXED && c.class <= C_LIMITED { return holds_inline(c.a, part); }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if holds_inline(fields[f].type_id, part) { return true; } } }
    if c.class == C_ENUM { for v in c.fields..c.fields + c.field_count { if variants[v].payload >= 0 && holds_inline(variants[v].payload, part) { return true; } } }
    return false;
}
fn base_of(path: i32) -> i32 { var p = path; while paths[p].kind != X_LOAD && paths[p].up > 0 { p = paths[p].up; } return p; }
// Whether what the caller gives could make place `l` lie in the array `c`.
fn may_meet(l: i32, c: Shorter) -> bool {
    let a = base_of(l); let b = base_of(c.path); if a == b { return false; } let x = paths[a].kind; if x == X_GLOBAL && paths[b].kind == X_GLOBAL { return false; }
    if x != X_GLOBAL && can_hold(c.element, paths[a].type_id) { return true; }
    var p = l; while p != a { if paths[p].kind == X_ELEMENT && paths[p].type_id == c.element { return true; } p = paths[p].up; }
    return false;
}
// Whether that could have made the array around it shorter since.
fn meets_any(p: i32) -> bool {
    if !paths[p].outside { return false; } while !paths[p].meets && paths[p].asked < shorter.len { if may_meet(p, shorter[paths[p].asked]) { paths[p].meets = true; } paths[p].asked++; } return paths[p].meets;
}
// The call among `rooted` after which the same goes for its arrays, or -1.
fn pending_calls(l: Loan, from: i64 = 0) -> i64 {
    let p = l.path; if !paths[p].outside { return -1; }
    while !paths[p].called && paths[p].checked < rooted.len { let r = rooted[paths[p].checked]; if may_meet_cuts(p, r.root, r.cuts) { paths[p].called = true; } paths[p].checked++; } if !paths[p].called { return -1; }
    for i in from..rooted.len { let r = rooted[i]; if r.cut > l.born && may_meet_cuts(p, r.root, r.cuts) { return i; } } return -1;
}
fn pending(l: Loan) -> bool { if meets_any(l.path) { for c in shorter { if paths[c.path].cut > l.born && may_meet(l.path, c) { return true; } } } return pending_calls(l) >= 0; }
// Whether something of the type can lie in an array that gets shorter.
var cut_types: i32[>..] = []; var goes: u8[>..] = [];
fn can_go(t: i32) -> bool {
    if goes.len <= t { goes.resize(types.len, 0); } if goes[t] == 0 { goes[t] = 1; for e in cut_types { if can_hold(e, t) { goes[t] = 2; break; } } } return goes[t] == 2;
}
fn add_pair(a: i32, b: i32, element: i32) { for p in pairs { if p.a == a && p.b == b && p.element == element { return; } } pairs.push(Pair { a, b, element }); }

var told: i32[>..] = [];
fn is_told(at: i32) -> bool { if quiet_round { would_tell = true; return true; } for t in told { if t == at { return true; } } told.push(at); return false; }
fn tell(at: i32, message: const u8[:]) { if is_told(at) { return; } tell_calls(at); error_at(at, message); }
// What is used, and which entry of which function uses it.
var using: i32 = 0; var using_at: i32 = 0; var going: i64 = 0;
fn tell_gone(at: i32, gone: i32) {
    let by = if gone < 0 { -gone } else { gone }; let returned = gone < 0 && same(text[by as i64..by + 6], "return"); if is_told(if gone < 0 && !returned { at } else { by }) { return; }
    if returned { also(SAY_HELP, "return an owned value or a reference derived from a caller-provided parameter (§5.1)"); tell_calls(by); error_at(by, "returned reference points into this invocation's local or temporary storage"); return; }
    var s = str(if gone < 0 { "a reference is used after what it leads to has ended" } else { "array shrink invalidates a reference or holder that is used afterward" }); let name = name_used(using); if name >= 0 { format(s, ": `", name_text(name), "`"); let from = declared_near(at, -1, name); if from >= 0 { s.append(" (declared at "); place_text(s, from); s.push(')'); } }
    if gone < 0 { also(SAY_SHOWN, "it ended", by); tell_calls(at); error_at(at, s); return; }
    if at != by { also(SAY_SHOWN, "it is used", at); } also(SAY_HELP, "finish using or copy any references/slices into the array before shrinking or clearing it (§5.1)"); tell_calls(by); error_at(by, s);
}
// Another argument of the call leads into the array that it makes shorter.
fn tell_argument(at: i32) { if is_told(at) { return; } var s = str("array shrink invalidates a reference or holder that is used afterward"); let name = name_used(using); if name >= 0 { format(s, ": `", name_text(name), "`"); } if using >= 0 { s.append(", which the call gets as well"); } tell_calls(at); error_at(at, s); }
// The name of the variable that an entry is the value of, or what it is read from.
fn name_used(start: i32) -> i32 {
    if start < 0 { return if -1 - start < globals.len { globals[-1 - start].name } else { -1 }; } var k = start; var count = 0; while k > 0 && count < 30 {
        let e = trace[k]; let wanted = if e.kind == X_GET { -1 - e.a } else { k };
        var i = var_names.len - 1; while i >= 0 { if var_names[i].maker == going as i32 && var_names[i].entry == wanted { return var_names[i].name; } i--; }
        if e.kind < X_PART || e.kind > X_LOAD { return -1; } k = e.a; count++;
    }
    return -1;
}
// The functions around a place in the text that changes or uses something.
fn tell_calls(at: i32) {
    var k = using_at; let first = traced[going].first; while k > first && trace[k].at != at { k--; } var count = 0; if k <= first { return; }
    var i = copies.len - 1; while i >= 0 && count < 6 { let c = copies[i]; if c.maker == going as i32 && c.first <= k && k < c.last && fns[c.f].name >= W_MAIN { also(SAY_IN, str("in fn ", name_text(fns[c.f].name), " (called from "), name_near(c.at), ")"); count++; } i--; }
    var x = going as i32; while x >= 0 && count < 8 {
        let f: i64 = instances[x].f; if fns[f].name < W_MAIN || name_text(fns[f].name)[0] == ' ' { return; } let one = if x < asked_by.len { asked_by[x] } else { AskedBy { -1, -1 } }; let more = one.at >= 0 && one.maker > 0 && one.maker != x && fns[instances[one.maker].f].name >= W_MAIN;
        also(SAY_IN, str("in fn ", name_text(fns[f].name), if more { " (called from " } else { " (" }), if more { name_near(one.at) } else { function_place(f) }, ")"); count++; if !more { return; } x = one.maker;
    }
}
// Places that the caller can give as one: the types say whether, and two globals are two.
fn could_be_one(a: i32, b: i32) -> bool { let x = base_of(a); let y = base_of(b); return x != y && (paths[x].kind != X_GLOBAL || paths[y].kind != X_GLOBAL); }
fn has_gone(s: i32) -> bool { if s > 0 { for i in sets[s].first..sets[s].first + sets[s].count { if gone_since(loans[i]) != 0 { return true; } } } return false; }
fn add_same(a: i32, b: i32) { for s in sames { if s.a == a && s.b == b { return; } } sames.push(Pair { a, b, 0 }); }
fn use_loan(l: Loan, at: i32) {
    let gone = gone_since(l); if gone != 0 { tell_gone(at, gone); return; }
    if !paths[l.path].outside { return; }
    if meets_any(l.path) { for c in shorter { if paths[c.path].cut > l.born && may_meet(l.path, c) { add_pair(l.path, c.path, c.element); } } }
    var c = pending_calls(l); while c >= 0 { add_pair(l.path, rooted[c].root, -1 - rooted[c].cuts); c = pending_calls(l, c + 1); }
    // Whether it is gone, only the caller knows.
    let from = base_of(l.path); if paths[from].kind == X_LOAD && puts.len > 0 { let a = paths[from].up; for b in puts { if b != a && kept_type(b) == paths[from].type_id && could_be_one(a, b) && has_gone(paths[b].held) { add_same(a, b); } } }
    if paths[from].kind == X_LOAD && !paths[from].used && can_go(paths[from].type_id) { paths[from].used = true; used_paths.push(from); }
}
fn has_name(p: i32) -> bool { return (trace[paths[p].key].a & 2) != 0; }
// What the distances in a place of this function lead to. One without a name
// can lead anywhere, because whoever writes it to its place writes new distances.
fn links_of(p: i32) -> i32 { var c = paths[p].child; while c > 0 { if paths[c].kind == X_LINK { return c; } c = paths[c].next; } return 0; }
fn keep_link(place: i32, l: Loan) { start_set(); add_loan(l.path, l.born, l.gone); let set = end_set(); var c = links_of(place); if c == 0 { c = path_to(place, X_LINK, 0, 0); set_held(c, set); } else { add_to(c, set, 0); } }
// The value comes from place `own` if `moved`: 1 if what leads into that moves with it, 2, or 3 for one that may have a name, if it can't be known whether any does.
fn link_to(a: i32, to: Loan, at: i32, moved: i32 = 0, own: i32 = 0) {
    let b = to.path; let x = base_of(a); let y = base_of(b); let k = paths[x].kind; let l = paths[y].kind;
    if moved > 0 && y == own && (moved == 1 || links_of(y) == 0 && (moved == 2 || l == X_LOCAL && !has_name(y))) { if moved == 1 && k == X_LOCAL && links_of(y) > 0 { keep_link(x, Loan { x, now, 0 }); } return; }
    if k == X_LOCAL && (x == y || l == X_PARAM || !has_name(x)) { keep_link(x, if x == y { Loan { x, now, 0 } } else { to }); return; } if k == X_LOAD || l == X_LOAD { return; }
    if x != y && l != X_PARAM && (k != X_PARAM || l == X_LOCAL) { tell(at, "a distance can only lead into the array or struct that it belongs to"); return; } if !paths[x].outside || !paths[y].outside { return; }
    for p in links_kept { if p.a == x && p.b == y { return; } } links_kept.push(Pair { x, y, 0 });
}
// What leads into such a place can have been read there.
fn with_links(s: i32) -> i32 {
    var some = false; for i in sets[s].first..sets[s].first + sets[s].count { let b = base_of(loans[i].path); if paths[b].kind == X_LOCAL && links_of(b) > 0 { some = true; } } if !some { return s; }
    start_set(); for i in sets[s].first..sets[s].first + sets[s].count { let l = loans[i]; add_loan(l.path, l.born, l.gone); let b = base_of(l.path); if paths[b].kind == X_LOCAL { let far = links_of(b); if far > 0 { add_kept(far, 0); } } } return end_set();
}
fn use_set(s: i32, at: i32) { for i in sets[s].first as i64..sets[s].first + sets[s].count { use_loan(loans[i], at); } }

// ---- one function ------------------------------------------------------------------------------

// Every place of a value of the type that keeps a reference, and what that leads to.
struct Spot { path: i32, to: i32 }
var spots: Spot[>..] = [];
recursive fn find_spots(p: i32, t: i32, depth: i64) {
    let c = types[t]; if depth > 8 || !keeps_refs(t) { return; }
    if c.class == C_REF || c.class == C_SLICE { spots.push(Spot { p, types[c.a].base }); return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { find_spots(path_to(p, X_PART, fields[f].offset as! i32, 0), fields[f].type_id, depth + 1); } return; }
    if c.class == C_ENUM { for v in c.fields..c.fields + c.field_count { if variants[v].payload >= 0 { find_spots(p, variants[v].payload, depth + 1); } } return; }
    find_spots(path_to(p, if c.class == C_FIXED { X_ITEM } else { X_ELEMENT }, 0, c.a), c.a, depth + 1);
}
fn forget_spots(p: i32, t: i32) { let from = spots.len; find_spots(p, t, 0); for i in from..spots.len { if paths[spots[i].path].held != 0 { set_held(spots[i].path, 0); } } spots.resize(from); }
// The arrays that types of indexes name, which can't get shorter.
struct Lasting { g: i32, offset: i32, index: i32 }
var lasting: Lasting[>..] = [];
fn find_lasting() { if index_used { for t in types { if t.index > 0 { var g: i32 = 0; var offset: i32 = 0; if index_array(t.index, g, offset) == C_GROW { lasting.push(Lasting { g, offset, t.index }); } } } } }
fn must_last(p: i32, at: i32) {
    var offset: i32 = 0; var q = p; while paths[q].kind == X_PART { offset += paths[q].key; q = paths[q].up; } if paths[q].kind != X_GLOBAL { return; }
    for l in lasting { if l.g == paths[q].key && l.offset == offset { var s: u8[>..] = []; s.append("an array can't get shorter if a type is made of its indexes:"); index_text(l.index, s); tell(at, s); return; } }
}
fn shorten(p: i32, element: i32, all: bool, alone: bool, at: i32, floor: i32) {
    if lasting.len > 0 { must_last(p, at); }
    now++; var c = cell(p); if floor > 0 { c.top = now; c.floor = floor; } else { c.cut = now; } c.by = at; change(c); if floor > 0 { return; }
    if paths[p].outside { if !paths[p].listed { paths[p].listed = true; shorter.push(Shorter { p, element }); } }
    if all && alone && !paths[p].many && keeps_refs(element) { forget_spots(path_to(p, X_ELEMENT, 0, element), element); }
}
fn value(first: i32, id: i32) -> i32 { return if id < first { 0 } else { values[id - first] }; }
// Arrays that have a name: of a global, or with g < 0 of a struct of type -1 - g,
// for types with a lot of them. What a function makes shorter of those is one set
// of bits. Functions that call each other share it.
struct Named { g: i32, offset: i32, element: i32, next: i32 }
var named: Named[>..] = []; var named_by: i32[>..] = [];      // by owner
var has_many: u8[>..] = [];        // by type
var words: i64 = 0;                // how many hold the bits
var reached: u64[>..] = [];        // for each type, the arrays whose elements can be or have one
var reached_at: i32[>..] = []; var reached_for: i32[>..] = [];
// Whether structs of the type have many arrays that can get shorter.
fn many_arrays(t: i32) -> bool {
    if t <= 0 { return false; } if has_many.len <= t { has_many.resize(types.len, 0); }
    if has_many[t] == 0 { var n = 0; if types[t].class == C_STRUCT { for f in types[t].fields..types[t].fields + types[t].field_count { if types[fields[f].type_id].class == C_GROW { n++; } } } has_many[t] = if n >= 12 { 2 } else { 1 }; } return has_many[t] == 2;
}
fn named_id(owner: i32, offset: i32, element: i32) -> i32 {
    let at = head_of(owner); if at >= named_by.len { named_by.resize(at + 64, -1); } var n = named_by[at]; while n >= 0 { let one: const Named& = named[n]; if one.offset == offset && one.element == element { return n; } n = one.next; }
    if words > 0 { return -1; } let id = named.len as i32; named.push(Named { owner, offset, element, named_by[at] }); named_by[at] = id; return id;
}
fn has_cut(set: i32, id: i32) -> bool { return (all_cuts[set * words + id / 64] >> ((id & 63) as u64) & 1) != 0; }
var bits: u64[>..] = [];           // a set that is made
fn start_cuts() { bits.clear(); bits.resize(words, 0); }
fn add_cut(id: i32) { bits[id / 64] |= 1 as u64 << (id & 63) as u64; }
fn add_cuts(set: i64) { if set > 0 { for k in 0..words { bits[k] |= all_cuts[set * words + k]; } } }
fn known_cuts() -> i64 { let ready = all.cut_sets; fence(); var same = 0; while same < ready { var k = 0; while k < words && all_cuts[same * words + k] == bits[k] { k++; } if k == words { break; } same++; } return if same < ready { same } else { -1 }; }
fn find_cuts() -> i32 {
    var at = known_cuts(); if at < 0 { lock(); at = known_cuts(); if at < 0 { at = all.cut_sets; all_cuts.append(bits); fence(); all.cut_sets++; } unlock(); } return at as i32;
}
fn reach_of(t: i32) -> i64 {
    if reached_at.len <= t { reached_at.resize(types.len, -1); reached_for.resize(types.len, 0); }
    if reached_at[t] < 0 { reached_at[t] = reached.len as i32; reached.resize(reached.len + words, 0); }
    let at: i64 = reached_at[t]; var i = reached_for[t]; while i < named.len { if can_hold(named[i].element, t) { reached[at + i / 64] |= 1 as u64 << (i & 63) as u64; } i++; } reached_for[t] = i; return at;
}
// Whether what the caller gives could make place `l` lie in one of the arrays.
fn may_meet_cuts(l: i32, root: i32, set: i32) -> bool {
    let a = base_of(l); if root == a || root > 0 && !paths[root].outside { return false; } var p = l;
    loop { let q = paths[p]; if p == a && q.kind == X_GLOBAL { return false; } if q.kind == X_ELEMENT || p == a { let at = reach_of(q.type_id); for k in 0..words { if (reached[at + k] & all_cuts[set * words + k]) != 0 { return true; } } } if p == a { return false; } p = q.up; }
    return false;
}
// The arrays of the set get shorter that belong to `root`.
fn shorten_all(root: i32, set: i32, at: i32) {
    if set == 0 { return; } var i = 0; while i < rooted.len && (rooted[i].root != root || rooted[i].cuts != set) { i++; } if i == rooted.len { rooted.push(Rooted { root, set }); }
    if root > 0 { paths[root].rooted = true; } change(Cell { ROOTS + i as i32, -1, now, at });
}
struct Got { call: i32, leaf: i32, set: i32 }
var got: Got[>..] = [];
// What each node of the summary stands for here. These sets are only needed during the call.
var subs: Span[>..] = []; var sub_loans: Loan[>..] = [];
var put_here: i32[>..] = [];       // where it stored: two of its places can be one here
// What goes with a return from a function further out has to stay when all between ends.
fn carry(x: i64, s: i32, at: i32) {
    for l in loans[sets[s].first..sets[s].first + sets[s].count] {
        let b = base_of(l.path); let p = paths[b];
        if p.kind == X_LOCAL { tell(at, "a reference to what ends here goes with a return from a function further out"); return; }
        if p.kind == X_PARAM && p.key < 64 { summaries[x].carries |= 1 as u64 << p.key as u64; }
    }
}
fn call_summary(x: i64, e: Fact, id: i32, first: i32) {
    let s = summaries[e.a]; let at = e.at;
    for i in e.b..e.b + e.c { using = trace_args[i]; use_set(value(first, trace_args[i]), at); }
    if s.carries != 0 { for i in 0..min(e.c, 64) { if ((s.carries >> (i as u64)) & 1) != 0 { carry(x, value(first, trace_args[e.b + i]), at); } } }
    subs.clear(); sub_loans.clear(); put_here.clear();
    for i in s.nodes.first..s.nodes.first + s.nodes.count {
        let n = sum_nodes[i]; start_set();
        if n.kind == X_PARAM && n.key >= SHARED {
            var has = false; var k = shared_last[n.key - SHARED]; let to = n.key - SHARED + 1;
            while k >= 0 { let one = shared_places[k].entry; if one >= first && one < id && trace[one].kind == X_LOCAL && trace[one].d == to { has = true; add_loan(path_to(0, X_LOCAL, one, trace[one].c), now, 0); } k = shared_places[k].next; }
            if !has { add_loan(path_to(0, X_PARAM, n.key, n.type_id), now, 0); }
        }
        else if n.kind == X_PARAM { if n.key < e.c { let v = value(first, trace_args[e.b + n.key]); for k in sets[v].first..sets[v].first + sets[v].count { let l = loans[k]; add_loan(l.path, now, gone_since(l)); } } }
        else if n.kind == X_GLOBAL { add_loan(path_to(0, X_GLOBAL, n.key, n.type_id), now, 0); }
        else {
            let u = subs[n.up];
            for k in u.first..u.first + u.count {
                let l = sub_loans[k];
                if n.kind == X_LOAD { let from = loans.len; add_kept(l.path, n.type_id); for m in from..loans.len { let gone = gone_since(loans[m]); loans[m].gone = gone; loans[m].born = now; } }
                else { add_loan(path_to(l.path, n.kind, n.key, n.type_id), l.born, l.gone); }
            }
        }
        subs.push(Span { sub_loans.len as i32, (loans.len - building) as i32 }); sub_loans.append(loans[building..]); loans.resize(building);
    }
    if s.coarse { coarse_at = now; }
    let last = s.items.first + s.items.count; var i = s.items.first; let before = now;
    var cut_named = false;
    loop {
        // The uses and pairs come first, then what gets shorter, then the rest.
        if !cut_named && (i == last || sum_items[i].kind > I_PAIR) { cut_named = true; now++; shorten_all(0, s.cuts, at); } if i == last { break; }
        let it = sum_items[i]; i++; if it.kind <= I_PAIR { var n = it.a; while sum_nodes[s.nodes.first + n].kind != X_PARAM && sum_nodes[s.nodes.first + n].up >= 0 && sum_nodes[s.nodes.first + n].kind != X_GLOBAL { n = sum_nodes[s.nodes.first + n].up; } let root = sum_nodes[s.nodes.first + n]; using = if root.kind == X_PARAM && root.key < e.c { trace_args[e.b + root.key] } else if root.kind == X_GLOBAL { -1 - root.key } else { 0 }; }
        if it.kind == I_USE { let x = subs[it.a]; for k in x.first..x.first + x.count { use_loan(sub_loans[k], at); } }
        else if it.kind == I_SAME {
            let x = subs[it.a]; let y = subs[it.b];
            for k in x.first..x.first + x.count { for m in y.first..y.first + y.count {
                let a = sub_loans[k].path; let b = sub_loans[m].path;
                if a == b { tell(at, "the call uses a reference after what it leads to is gone, as it has the same place under two names"); } else if paths[a].outside && paths[b].outside && could_be_one(a, b) { add_same(a, b); }
            } }
        }
        else if it.kind == I_PAIR && it.c < 0 {
            let x = subs[it.a]; let set = -1 - it.c; let y = if it.b >= 0 { subs[it.b] } else { Span { 0, 1 } };
            for k in x.first..x.first + x.count { for m in y.first..y.first + y.count {
                let l = sub_loans[k].path; let root = if it.b >= 0 { sub_loans[m].path } else { 0 }; var p = l; var inside = false;
                while p > 0 && paths[p].kind != X_LOAD { let up = paths[p].up; if paths[p].kind == X_ELEMENT { var its: i32 = 0; let id = find_name(up, paths[p].type_id, its); if id >= 0 && its == root && has_cut(set, id) { inside = true; } } p = up; }
                if inside { tell_argument(at); } else if paths[l].outside && (root == 0 || paths[root].outside) && may_meet_cuts(l, root, set) { add_pair(l, root, it.c); }
            } }
        }
        else if it.kind == I_PAIR {
            let x = subs[it.a]; let y = subs[it.b];
            for k in x.first..x.first + x.count { for m in y.first..y.first + y.count {
                let l = sub_loans[k].path; let c = Shorter { sub_loans[m].path, it.c }; var p = l; var inside = false;
                while p > 0 && paths[p].kind != X_LOAD { if paths[p].kind == X_ELEMENT && paths[p].up == c.path { inside = true; } p = paths[p].up; }
                if inside { tell_argument(at); } else if paths[l].outside && paths[c.path].outside && may_meet(l, c) { add_pair(l, c.path, c.element); }
            } }
        }
        else if it.kind == I_LINK { let x = subs[it.a]; let y = subs[it.b]; for k in x.first..x.first + x.count { for m in y.first..y.first + y.count { link_to(sub_loans[k].path, sub_loans[m], at); } } }
        else if it.kind == I_CUT { let x = subs[it.a]; for k in x.first..x.first + x.count { shorten(sub_loans[k].path, it.c, false, false, at, 0); } }
        else if it.kind == I_ROOT { let x = subs[it.a]; for k in x.first..x.first + x.count { shorten_all(sub_loans[k].path, s.cuts, at); } }
        else if it.kind == I_KEEP {
            start_set(); while i < last && sum_items[i].kind == I_OF { let o = sum_items[i]; i++; let x = subs[o.a]; for k in x.first..x.first + x.count { let l = sub_loans[k]; add_loan(l.path, if o.before { before } else { now }, if o.c != 0 { o.c } else { l.gone }); } }
            let set = end_set(); let x = subs[it.a];
            var b = it.a; while sum_nodes[s.nodes.first + b].kind != X_LOAD && sum_nodes[s.nodes.first + b].up >= 0 { b = sum_nodes[s.nodes.first + b].up; } let y = subs[b];
            let alone = y.count == 1 && !paths[sub_loans[y.first].path].many;
            for k in x.first..x.first + x.count { let p = sub_loans[k].path; paths[p].leads = it.c; var first_here = true; for q in put_here { if q == p { first_here = false; } } put_here.push(p);
                if alone && first_here { set_held(p, set); } else { add_to(p, set, it.c); }
                // Another name of the place leads there too from now on.
                for j in 0..s.nodes.count { let n = sum_nodes[s.nodes.first + j]; if n.kind != X_LOAD || n.up == it.a || n.type_id != it.c { continue; } var same = false; for m in subs[n.up].first..subs[n.up].first + subs[n.up].count { if sub_loans[m].path == p { same = true; } } if same { let old = subs[j]; let top = sub_loans.len; for m in old.first..old.first + old.count { let l = sub_loans[m]; sub_loans.push(l); } for m in sets[set].first..sets[set].first + sets[set].count { let l = loans[m]; sub_loans.push(l); } subs[j] = Span { top as i32, (sub_loans.len - top) as i32 }; } }
            }
        }
        else if it.kind == I_RESULT {
            start_set(); let leaf = it.a; i--; while i < last && sum_items[i].kind == I_RESULT && sum_items[i].a == leaf { let o = sum_items[i]; i++; let x = subs[o.b]; for k in x.first..x.first + x.count { let l = sub_loans[k]; add_loan(l.path, if o.before { before } else { now }, if o.c != 0 { o.c } else { l.gone }); } }
            let set = end_set(); got.push(Got { id, leaf, set });
        }
    }
}
fn add_to(p: i32, set: i32, to: i32) {
    if paths[p].held > 0 && has_all(paths[p].held, set) { return; }
    start_set(); add_kept(p, to); for i in sets[set].first..sets[set].first + sets[set].count { let l = loans[i]; add_loan(l.path, l.born, l.gone); } let s = end_set();
    set_held(p, s);
}
fn go_through(x: i64) {
    going = x;
    let range = traced[x]; let first = range.first; in_first = x == 0; paths.clear(); paths.push(Path { up: 0, kind: 0, many: false, outside: false, key: 0, type_id: 0 });
    rooted.clear(); loans.clear(); sets.clear(); sets.push(Span { 0, 0 }); now = 0; coarse_at = 0; held_slots.clear(); met_slots.clear(); changes.clear(); ways.clear(); saved.clear(); mores.clear(); opens.clear(); shorter.clear(); pairs.clear(); sames.clear(); puts.clear(); outs.clear(); used_paths.clear(); links_kept.clear(); got.clear(); stamped = 0; memos.clear(); memo_cells.clear();
    values.clear(); values.resize((range.end - first) as i64, 0); opens.push(Open { label: -1, mark: 0, at: 0, ways: 0, saved: 0, mores: 0, began: 0 });
    var i = first;
    while i < range.end {
        let e = trace[i]; let k = i - first; using_at = i; using = e.a; i++;
        if e.kind <= X_LAST {
            if e.kind == 0 { continue; } let a = sets[if e.kind >= X_PART && e.kind <= X_LOAD { value(first, e.a) } else { 0 }];
            if e.kind == X_LOCAL { let p = path_to(0, X_LOCAL, i - 1, e.c); if keeps_refs(e.c) { forget_spots(p, e.c); } let far = links_of(p); if far > 0 { set_held(far, 0); }
                // What runs before `main` has its places for good, but a loop uses them again.
                if in_first && (e.a & 1) != 0 { if paths[p].ended == 0 { let q = path_to(p, X_DROP, 0, 0); paths[p].ended = q; } now++; change(Cell { paths[p].ended, -1, now, e.at }); } start_set(); add_loan(p, now, 0); }
            else if e.kind == X_PARAM { start_set(); add_loan(path_to(0, X_PARAM, e.a, e.c), 0, 0); }
            else if e.kind == X_GLOBAL { start_set(); add_loan(path_to(0, X_GLOBAL, e.a, e.c), 0, 0); }
            else if e.kind == X_GET { values[k] = if e.a < held_slots.len { max(held_slots[e.a], 0) } else { 0 }; continue; }
            else if e.kind == X_RESULT { var g = value(first, e.a) as i64; var s: i32 = 0; while g < got.len && got[g].call == e.a { if got[g].leaf == e.b { s = got[g].set; } g++; } values[k] = with_links(s); continue; }
            else {
                if a.count == 0 { continue; } if e.kind != X_PART && e.kind != X_ITEM { for m in a.first..a.first + a.count { use_loan(loans[m], e.at); } }
                start_set();
                for m in a.first..a.first + a.count {
                    let l = loans[m]; let p = path_to(l.path, X_PART, e.d, 0);
                    if e.kind == X_LOAD && e.b == 1 { var q = p; while paths[q].kind != X_ELEMENT && paths[q].kind != X_LOAD && paths[q].up > 0 { q = paths[q].up; } let b = base_of(q); let far = if paths[b].kind == X_LOCAL { links_of(b) } else { 0 }; if far > 0 { let h = paths[far].held; for i in sets[h].first..sets[h].first + sets[h].count { let o = loans[i]; if o.path == b { add_loan(q, now, 0); } else { add_loan(o.path, o.born, o.gone); } } } else { add_loan(q, now, 0); } } else if e.kind == X_LOAD { add_kept(p, e.c); } else if e.kind == X_PART { add_loan(p, l.born, l.gone); } else if e.kind == X_ITEM { add_loan(path_to(p, X_ITEM, 0, e.c), l.born, l.gone); }
                    else { add_loan(path_to(p, X_ELEMENT, 0, e.c), now, gone_since(l)); }
                }
            }
            let one = end_set(); values[k] = one; continue;
        }
        if e.kind == X_MARK { now++; values[k] = now; now++; }
        else if e.kind == X_SET {
            if e.a >= held_slots.len { held_slots.resize(e.a + 64, -1); met_slots.resize(e.a + 64, 0); }
            let v = value(first, e.b); if held_slots[e.a] != v { change(Cell { -1 - e.a, v }); }
        }
        else if e.kind == X_STORE {
            let a = sets[value(first, e.a)]; let v = value(first, e.b);
            for m in a.first..a.first + a.count { let l = loans[m]; use_loan(l, e.at); let p = path_to(l.path, X_PART, e.d, 0); paths[p].leads = e.c; if a.count == 1 && !paths[p].many { set_held(p, v); } else { add_to(p, v, e.c); } }
        }
        else if e.kind == X_LINK { var own: i32 = 0; if e.c > 0 && trace[e.b].kind == X_LOAD { let s = sets[value(first, trace[e.b].a)]; if s.count > 0 { own = base_of(loans[s.first].path); } } let a = sets[value(first, e.a)]; let b = sets[value(first, e.b)]; for m in a.first..a.first + a.count { for n in b.first..b.first + b.count { let l = loans[n]; if e.c > 0 { use_loan(l, e.at); } link_to(loans[m].path, l, e.at, e.c, own); } } }
        else if e.kind == X_COPY {
            let a = sets[value(first, e.a)]; let b = sets[value(first, e.b)]; using = e.b; use_set(value(first, e.b), e.at); using = e.a; if a.count == 0 { continue; }
            spots.clear(); for m in b.first..b.first + b.count { find_spots(loans[m].path, e.c, 0); } let every = spots.len / max(b.count as i64, 1); if every == 0 { continue; }
            for m in a.first..a.first + a.count {
                let top = spots.len; let to = loans[m].path; find_spots(to, e.c, 0);
                for s in 0..min(every, spots.len - top) {
                    let p = spots[top + s].path; paths[p].leads = spots[top + s].to; start_set(); var j = s; while j < top { add_kept(spots[j].path, spots[j].to); j += every; }
                    if a.count > 1 || paths[p].many { add_kept(p, spots[top + s].to); } let set = end_set(); set_held(p, set);
                }
                spots.resize(top);
            }
        }
        else if e.kind == X_CUT { let a = sets[value(first, e.a)]; for m in a.first..a.first + a.count { let l = loans[m]; use_loan(l, e.at); let p = path_to(l.path, X_PART, e.d, 0); if e.b == 2 { if a.count == 1 && !paths[p].many { forget_spots(path_to(p, X_ELEMENT, 0, e.c), e.c); } continue; } shorten(p, e.c, e.b == 1, a.count == 1, e.at, if e.start > first { values[e.start - first] } else { 0 }); } }
        else if e.kind == X_DROP {
            var l = e.b; now++; while l >= e.a {
                if trace[l].last < 0 && trace[l].start >= e.d { let s = value(first, l); if s > 0 { let p = loans[sets[s].first].path; if paths[p].ended == 0 { let q = path_to(p, X_DROP, 0, 0); paths[p].ended = q; } change(Cell { paths[p].ended, -1, now, e.at }); } }
                l = trace[l].b;
            }
        }
        else if e.kind == X_CARRY && far_rooms[e.b].viewed {
            var s = value(first, e.a); if e.c > 0 { let a = sets[s]; spots.clear(); for m in a.first..a.first + a.count { find_spots(loans[m].path, e.c, 0); } start_set(); for p in spots { add_kept(p.path, p.to); } s = end_set(); }
            use_set(s, e.at); carry(x, s, e.at);
        }
        else if e.kind == X_USE { use_set(value(first, e.a), e.at); }
        else if e.kind == X_CALL { values[k] = got.len as i32; call_summary(x, e, i - 1, first); }
        else if e.kind == X_RETURN {
            for n in 0..e.c {
                let s = value(first, trace_args[e.b + n]); using = trace_args[e.b + n]; use_set(s, e.at);
                for m in sets[s].first..sets[s].first + sets[s].count { let l = loans[m]; let gone = gone_since(l); if !paths[l.path].outside { if gone == 0 && paths[base_of(l.path)].kind == X_LOCAL { tell(e.at, "returned reference points into this invocation's local or temporary storage"); } continue; } var has = false; for o in outs { if o.leaf == n && o.path == l.path && (o.gone != 0) == (gone != 0) { has = true; } } if !has { outs.push(Out { n, l.path, gone, pending(l) }); } }
            }
            leave_for(0);
        }
        else if e.kind == X_BLOCK || e.kind == X_LOOP { opens.push(Open { label: e.a, mark: changes.len, at: i, ways: ways.len, saved: saved.len, mores: mores.len, began: now }); now++; if e.kind == X_LOOP && values[k] > 0 { start_from(memos[values[k] - 1]); } }
        else if e.kind == X_JUMP { var o = opens.len - 1; while o > 0 && opens[o].label != e.a { o--; } if o > 0 { leave_for(o); } }
        else if e.kind == X_END {
            var o = opens.len - 1; while o > 0 && opens[o].label != e.a { o--; } if o == 0 { continue; } opens.resize(o + 1);
            if e.b == 0 { leave_for(o); }
            if trace[opens[o].at - 1].kind == X_BLOCK { join_ways(o, false); opens.pop(); continue; }
            if opens[o].way < 0 || opens[o].rounds > 6 { undo(opens[o].mark); opens.pop(); continue; }
            if !join_ways(o, true) && !(shorter_now > opens[o].cuts && matters(o, i, first)) { if shorter_now > 0 { give_more(o); } undo(opens[o].mark); opens.pop(); continue; }
            // Once more, from what the end of the loop brings.
            keep_start(o, opens[o].at - 1 - first); opens[o].rounds++; opens[o].cuts = shorter_now; opens[o].way = -1; for q in 0..o { while opens[q].way >= opens[o].ways { opens[q].way = ways[opens[q].way].label_next; } }
            ways.resize(opens[o].ways); saved.resize(opens[o].saved); mores.resize(opens[o].mores); i = opens[o].at as! i32;
        }
    }
    join_ways(0, false); summarize(x);
}
recursive fn node_of(p: i32) -> i32 {
    if paths[p].node >= 0 { return paths[p].node; } let q = paths[p]; let up: i32 = if q.up > 0 { node_of(q.up) } else { -1 };
    let h = ((if up >= 0 { new_nodes[up].hash } else { 7 }) * 0x9E3779B1 + q.kind) * 0x85EBCA77 + (q.key as i64) * 0xC2B2AE3D + q.type_id; new_nodes.push(Node2 { up, q.kind, q.key, q.type_id, h ^ h >> 29 });
    paths[p].node = new_nodes.len as i32 - 1; return paths[p].node;
}
fn cut_id(c: Shorter) -> i32 { var root: i32 = 0; return find_name(c.path, c.element, root); }
// Whether a parameter itself leads there.
fn is_given(p: i32) -> bool { return paths[base_of(p)].kind == X_PARAM; }
recursive fn summarize(x: i64) {
    let f = instances[x].f; let lasts = x == 0 || fns[f].name == W_MAIN;      // nothing runs after it
    // What it makes shorter itself and by its calls, of arrays with a name.
    start_cuts();
    for c in shorter { let id = cut_id(c); if id >= 0 && paths[c.path].cut > 0 { add_cut(id); let b = base_of(c.path); if paths[b].kind != X_GLOBAL || many_arrays(paths[b].type_id) { paths[b].rooted = true; } } }
    for r in rooted { add_cuts(r.cuts); } add_cuts(summaries[x].cuts); summaries[x].cuts = find_cuts();
    new_nodes.clear(); new_items.clear();
    let coarse = summaries[x].coarse;
    for p in used_paths { if !coarse { let n = node_of(p); new_items.push(Item { I_USE, n }); } }
    for p in sames { if coarse && !(is_given(p.a) && is_given(p.b)) { continue; } let a = node_of(p.a); let b = node_of(p.b); new_items.push(Item { I_SAME, a, b }); }
    for p in pairs { if coarse && !is_given(p.a) { continue; } let a = node_of(p.a); let b: i32 = if p.b == 0 { -1 } else { node_of(p.b) }; new_items.push(Item { I_PAIR, a, b, p.element }); }
    for c in shorter { let id = cut_id(c); if id < 0 && paths[c.path].cut > 0 { let n = node_of(c.path); new_items.push(Item { I_CUT, n, 0, c.element }); } }
    for p in links_kept { let a = node_of(p.a); let b = node_of(p.b); new_items.push(Item { I_LINK, a, b }); }
    var c: i32 = 1; while c < paths.len { if paths[c].rooted && paths[c].outside { let n = node_of(c); new_items.push(Item { I_ROOT, n }); } c++; }
    stamped++; let count = changes.len;
    for i in 0..count {
        let p = changes[i].id; if p < 0 || p >= ROOTS || !once(p) || paths[p].held < 0 || !paths[p].outside { continue; } let set = sets[paths[p].held]; let n: i32 = if coarse { 0 } else { node_of(p) };
        if set.count == 1 { let l = loans[set.first]; if paths[l.path].kind == X_LOAD && paths[l.path].up == p && l.born == 0 { continue; } }
        if !coarse { new_items.push(Item { I_KEEP, n, 0, kept_type(p) }); }
        for k in set.first..set.first + set.count { let l = loans[k]; if !paths[l.path].outside { let b = base_of(l.path); if paths[b].kind == X_LOCAL && !lasts { tell(trace[paths[b].key].at, "a reference to this is still kept after the function ends"); } continue; } if coarse { continue; } let gone = gone_since(l); let m = node_of(l.path); let before = pending(l); new_items.push(Item { I_OF, m, 0, gone, before }); }
    }
    var leaf: i32 = 0; var most: i32 = -1; for o in outs { most = max(most, o.leaf); }
    while leaf <= most { for o in outs { if o.leaf == leaf && (!coarse || is_given(o.path)) { let n = node_of(o.path); new_items.push(Item { I_RESULT, leaf, n, o.gone, o.before }); } } leaf++; }
    if !coarse && new_nodes.len > MOST_NODES { summaries[x].coarse = true; for i in 0..paths.len { paths[i].node = -1; } summarize(x); return; }
    var hash = 0; for it in new_items { let a = if it.kind == I_RESULT { it.a as i64 } else { new_nodes[it.a].hash }; let b = if (it.kind == I_PAIR || it.kind == I_SAME || it.kind == I_LINK || it.kind == I_RESULT) && it.b >= 0 { new_nodes[it.b].hash } else { it.b as i64 }; let h = ((a * 31 + b) * 0x9E3779B1 + it.kind) * 0xC2B2AE3D + (if it.c != 0 { 1 } else { 0 }); hash += h ^ h >> 31; } hash = hash * 31 + summaries[x].cuts;
    lock(); let nodes_at = sum_nodes.len; let first = sum_items.len; sum_nodes.append(new_nodes); sum_items.append(new_items); unlock();
    summaries[x].nodes = Span { nodes_at as i32, new_nodes.len as i32 }; summaries[x].items = Span { first as i32, new_items.len as i32 }; summaries[x].hash = hash + summaries[x].carries as! i64;
}

// ---- all of them ---------------------------------------------------------------------------------

// Most arrays that get shorter have no references into them that live on: each
// is used at once. That needs no summaries. An array is known by its name, which
// is a global or a type with many arrays and its place there, or else only by the
// type of its elements.
struct Arrays { element: i32, offset: i32, size: i32, next: i32 }      // size: of a stretch that is given away as a whole, else 0
var held_arrays: Arrays[>..] = []; var held_by: i32[>..] = [];        // by owner
var held_types: u8[>..] = [];      // 1: of elements of arrays with names, 2: of others
// The owner as `Named` has it, or NOBODY.
let NOBODY: i32 = -2147483647;
fn owner_of(entry: i32, d: i32, offset: i32&) -> i32 {
    var e = entry; offset = d; while trace[e].kind == X_PART { offset += trace[e].d; e = trace[e].a; } let t = trace[e];
    if t.kind == 0 || t.kind == X_GET || t.kind > X_LAST || t.c <= 0 { return NOBODY; } return if many_arrays(t.c) { -1 - t.c } else if t.kind == X_GLOBAL { t.a } else { NOBODY };
}
fn head_of(owner: i32) -> i64 { return if owner < 0 { globals.len - 1 - owner } else { owner }; }
fn is_held(owner: i32, offset: i32, t: i32) -> bool {
    var h = held_by[head_of(owner)]; while h >= 0 { let one = held_arrays[h]; if one.size == 0 && one.offset == offset && one.element == t || held_types[t] >= 2 && offset >= one.offset && offset < one.offset + one.size { return true; } h = one.next; } return false;
}
fn hold_array(owner: i32, one: Arrays) { let at = head_of(owner); var h = held_by[at]; while h >= 0 { let o = held_arrays[h]; if o.offset == one.offset && o.element == one.element && o.size == one.size { return; } h = o.next; } held_arrays.push(Arrays { one.element, one.offset, one.size, held_by[at] }); held_by[at] = held_arrays.len as i32 - 1; }
fn lives_on(entry: i32, whole: bool) {
    if entry == 0 { return; }
    if whole {
        // The array itself is what somebody else gets, or what has it.
        var offset: i32 = 0; let owner = owner_of(entry, 0, offset);
        if owner != NOBODY { let t = trace[entry].c; let size = if t > 0 { types[t].size } else { 0 }; if !(owner == -1 - t) { hold_array(owner, Arrays { 0, offset, size as! i32, 0 }); } else if types[fields[types[t].fields].type_id].class == C_GROW { hold_array(owner, Arrays { 0, 0, 1, 0 }); } }
    }
    var e = entry;
    while e > 0 {
        let t = trace[e]; if t.kind == X_LOCAL { trace[e].last = -1; } if t.kind == X_LOAD && t.b == 1 { e = t.a; continue; } if t.kind < X_PART || t.kind > X_ELEMENT { return; }
        if t.kind == X_ELEMENT {
            if t.b == 1 { return; } trace[e].b = 1; var offset: i32 = 0; let owner = owner_of(t.a, t.d, offset);
            if owner == NOBODY { held_types[t.c] |= 2; } else { held_types[t.c] |= 1; hold_array(owner, Arrays { t.c, offset, 0, 0 }); }
        }
        e = t.a;
    }
}
// Arrays that a cut through a reference can reach get their names too.
var loose: u8[>..] = [];
recursive fn name_arrays(owner: i32, t: i32, offset: i32) {
    let c = types[t]; if c.class == C_GROW { let a = types[c.a].base; if loose[a] != 0 { named_id(owner, offset, a); } return; }
    if c.class == C_STRUCT && c.owner { for f in c.fields..c.fields + c.field_count { name_arrays(owner, fields[f].type_id, offset + fields[f].offset as i32); } }
}
// What a `checkfree` function runs may not check an index, wherever that is written.
fn find_checks() {
    var seen: bool[>..] = []; seen.resize(instances.len, false); var open: i32[>..] = [];
    for m in order { let x = made[m].instance; for i in traced[x].first..traced[x].end { let e = trace[i]; if e.kind == X_BOUND && e.b > 0 { tell(e.at, "this index is checked when the program runs, which a `checkfree` function can't do"); } else if e.kind == X_CALL && e.d > 0 && !seen[e.a] { seen[e.a] = true; open.push(e.a); } } }
    while open.len > 0 { let x = open.pop(); for i in traced[x].first..traced[x].end { let e = trace[i]; if e.kind == X_BOUND { tell(e.at, "this index is checked when the program runs, and a `checkfree` function calls this"); } else if e.kind == X_CALL && !seen[e.a] { seen[e.a] = true; open.push(e.a); } } }
}
fn find_held() {
    find_lasting();
    held_by.resize(globals.len + types.len, -1); named_by.resize(globals.len + types.len, -1); held_types.resize(types.len, 0); loose.resize(types.len, 0); goes.resize(types.len, 0);
    for m in order { let range = traced[made[m].instance]; var danger: i32 = 0; for i in range.first..range.end {
        let e = trace[i]; if e.kind >= X_PART && e.kind <= X_LOAD || e.kind >= X_STORE && e.kind <= X_USE { if danger > e.a { lives_on(e.a, false); } }
        if e.kind == X_LOCAL && e.d > 0 { trace[i].last = -1; }
        if e.kind == X_SET || e.kind == X_STORE { lives_on(e.b, true); } if e.kind == X_CALL || e.kind == X_RETURN { for k in e.b..e.b + e.c { lives_on(trace_args[k], true); } }
        if e.kind == X_CUT || e.kind == X_CALL || e.kind == X_LOOP || e.kind == X_DROP { danger = i; }
    } }
    // What each calls, once, and the arrays with names that it makes shorter itself.
    var last: i32[>..] = []; last.resize(instances.len, -1); goes_to.resize(instances.len, Goes {}); var cuts: i32[>..] = [];
    for m in order {
        let x = made[m].instance; let first = targets.len as i32; cuts.clear();
        for i in traced[x].first..traced[x].end {
            let e = trace[i]; if e.kind == X_CALL { if last[e.a] != x { last[e.a] = x; targets.push(e.a); } continue; } if e.kind != X_CUT { continue; } var offset: i32 = 0; let owner = owner_of(e.a, e.d, offset);
            if goes[e.c] == 0 { goes[e.c] = 1; }
            if lasting.len == 0 && !keeps_refs(e.c) && (if owner == NOBODY { held_types[e.c] == 0 } else { !is_held(owner, offset, e.c) }) { trace[i].kind = 0; continue; } if goes[e.c] == 1 { goes[e.c] = 2; cut_types.push(e.c); }
            if owner != NOBODY { let id = named_id(owner, offset, e.c); if e.b < 2 && e.start <= traced[x].first { cuts.push(id); } } else { loose[e.c] = 1; }
        }
        let end = targets.len as i32; targets.append(cuts); goes_to[x] = Goes { first, end, targets.len as i32 };
    }
    for t in 1..types.len as i32 { if many_arrays(t) { name_arrays(-1 - t, t, 0); } } if free_used { find_checks(); }
    for g, k in globals { if g.kind <= G_CONST && g.resolved > 0 && !many_arrays(g.resolved) { name_arrays(k as i32, g.resolved, 0); } }
    goes.clear(); goes.resize(types.len, 0);
}
var waiting: i32[>..] = [];
var visits_made: i32 = 0;
struct Goes { first: i32 = 0, end: i32 = 0, cuts_end: i32 = 0 }
var goes_to: Goes[>..] = []; var targets: i32[>..] = [];
// Functions that call each other, or one alone. `after`: about how much work
// depends on it, one after the other, its own included.
struct Group { first: i32, end: i32, after: i64 = 0 }
var groups: Group[>..] = []; var members: i32[>..] = []; var by_need: i32[>..] = [];
recursive fn find_groups(x: i32) {
    visits_made++; summaries[x].state = visits_made; summaries[x].low = visits_made; let at = waiting.len; waiting.push(x);
    for i in goes_to[x].first..goes_to[x].end {
        let y = targets[i]; if y == x { summaries[x].own = true; }
        if summaries[y].state == 0 { find_groups(y); summaries[x].low = min(summaries[x].low, summaries[y].low); } else if summaries[y].state > 0 { summaries[x].low = min(summaries[x].low, summaries[y].state); }
    }
    if summaries[x].low < summaries[x].state { return; }
    // All of them make shorter what any of them does.
    start_cuts(); let first = members.len; members.append(waiting[at..]); waiting.resize(at); var work: i64 = 1;
    for y in members[first..] { let to = goes_to[y]; work += (traced[y].end - traced[y].first) as i64;
        for i in to.end..to.cuts_end { add_cut(targets[i]); }
        for i in to.first..to.end { add_cuts(summaries[targets[i]].cuts); }
    }
    let every = find_cuts(); for y in members[first..] { summaries[y].cuts = every; summaries[y].state = ORDERED; summaries[y].group = groups.len as i32; } groups.push(Group { first as i32, members.len as i32, if members.len > first + 1 { 4 * work } else { work } });
}
let ORDERED: i32 = -2; let DONE: i32 = -1;
fn check_group(g: i64) {
    let group = groups[g]; let first: i64 = group.first; let end: i64 = group.end;
    for y in members[first..end] { for i in goes_to[y].first..goes_to[y].end { let z = targets[i]; while summaries[z].group != g as i32 && summaries[z].state != DONE { wait_a_little(); } } } fence();
    if end - first > 1 || summaries[members[first]].own {
        quiet_round = true;
        // Again those that call one whose summary is new.
        for y in members[first..end] { summaries[y].stale = true; } var changed = true;
        for round in 0..12 {
            changed = false; var k = end - 1;
            while k >= first {
                let y = members[k]; k--; if !summaries[y].stale { continue; } summaries[y].stale = false; let before = summaries[y].hash; would_tell = false; go_through(y); summaries[y].silent = !would_tell; if summaries[y].hash == before { continue; }
                changed = true; for z in members[first..end] { if !summaries[z].stale { for i in goes_to[z].first..goes_to[z].end { if targets[i] == y { summaries[z].stale = true; break; } } } }
            }
            if !changed { break; }
        }
        quiet_round = false; if changed { for y in members[first..end] { summaries[y].silent = false; } }
    }
    var k = end - 1; while k >= first { if !summaries[members[k]].silent { go_through(members[k]); } k--; } fence(); for y in members[first..end] { summaries[y].state = DONE; }
}
fn order_checks() {
    find_held(); words = named.len / 64 + 1; start_cuts(); find_cuts(); for m in order { if summaries[made[m].instance].state == 0 { find_groups(made[m].instance); } }
    // A group comes after those it calls, and the longest way to the end goes first.
    var own_work: i64[>..] = []; var g = groups.len - 1;
    while g >= 0 { let of = groups[g]; by_need.push(g as i32); own_work.push(of.after); g--; }
    for g in by_need {
        let of = groups[g]; for y in members[of.first..of.end] { for i in goes_to[y].first..goes_to[y].end { let z = summaries[targets[i]].group; if z != g { groups[z].after = max(groups[z].after, of.after + own_work[groups.len - 1 - z]); } } }
    }
    sort(by_need) { a, b => groups[a].after > groups[b].after || groups[a].after == groups[b].after && a < b };
}
fn check_all() {
    loop { lock(); let g = all.next_group; all.next_group++; unlock(); if g >= groups.len { return; } check_group(by_need[g]); }
}
// Whether who returns from a function further out always has one there.
fn check_leaves(first: const i32[:]) {
    for name, n in far_names {
        var seen: bool[>..] = []; seen.resize(instances.len, false); var open: i32[>..] = [0]; open.append(first); if n > 30 { return; }
        while open.len > 0 {
            let x = open.pop(); if seen[x] { continue; } seen[x] = true; var caught: i32 = 0;
            for i in traced[x].first..traced[x].end {
                let e = trace[i];
                if e.kind == X_CAUGHT { caught = e.a; } else if e.kind == X_CALL { if ((caught >> (n as! i32)) & 1) == 0 && !seen[e.a] { open.push(e.a); } caught = 0; }
                else if e.kind == X_LEAVE && e.a == n { var s: u8[>..] = "this can run without a call further out of `"; s.append(name_text(name)); s.append("`"); error_at(e.at, s); return; }
            }
        }
    }
}
