// What a function does with references, in the order it runs, for the lifetime
// checks: where each comes from, where it is kept and read again, and which
// arrays get shorter. life.goose goes through it once all functions are known.
import types;

// One that makes a reference or a place is named by its number: `from` of
// a value. The offset of a place counts from `start`, so that a field needs none
// of its own. `d` is such a distance from the start of number `a`.
struct Fact { kind: u8, at: i32, a: i32 = 0, d: i32 = 0, b: i32 = 0, c: i32 = 0, start: i32 = 0, last: i32 = 0 }
var last_local: i32 = 0;        // the last place in the frame that did not end
var noted: i32 = 0;             // where in the text the compiler is
var barrier: i32 = 0;           // the last entry that can change what an earlier one means
var telling: i32 = 0;           // the last one that matters where the ways of a block meet
struct Traced { first: i32 = 0, end: i32 = 0, writes: i64 = 0, never: i32 = 0, gives: i32 = 0, relay: i32 = 0, passes: i64[4] = [0; 4] }   // of each instance
// Places of a function that closures made in it use too. Each call gets what its
// closures do with them, in the functions that have such a place.
struct SharedPlace { entry: i32, next: i32 }

let X_LOCAL: u8 = 1;       // a place in the frame. c: its type, start: where, b: the one before
                           // that did not end, a: 1 if it never ends, d: its number if closures share it
let X_PARAM: u8 = 2;       // a: which one, or SHARED and the number of a shared place from 0. c: the type it leads to
let SHARED: i32 = 1 << 20;
let X_GLOBAL: u8 = 3;      // a: which one, c: its type
let X_PART: u8 = 4;
let X_ITEM: u8 = 5;        // of an array that keeps its length. c: the type
let X_ELEMENT: u8 = 6;     // of one that does not
let X_LOAD: u8 = 7;        // what is kept there, which leads to a c. b: as a distance,
                           // so in the same array, which has to keep what it leads to
let X_GET: u8 = 8;         // what variable a holds
let X_RESULT: u8 = 9;      // number b of call a
let X_LAST: u8 = 9;
let X_MARK: u8 = 21;       // the length of an array is read
let X_SET: u8 = 10;        // variable a gets b
let X_STORE: u8 = 11;      // the place gets b, which leads to a c
let X_COPY: u8 = 12;       // the place gets a c from b
let X_CUT: u8 = 13;        // the array there gets shorter, or is empty now if b: 1,
                           // or 2 if its places stay. c: of what,
                           // start: the X_MARK of the length that it goes back to
let X_USE: u8 = 14;
let X_CALL: u8 = 15;       // a: the instance, b: first in trace_args, c: how many
let X_RETURN: u8 = 16;     // b, c: the same
let X_BLOCK: u8 = 17;      // a: label
let X_LOOP: u8 = 18;
let X_JUMP: u8 = 19;       // and what follows runs too if b
let X_END: u8 = 20;        // b: nothing comes here from above
let X_LINK: u8 = 23;       // a distance to b is kept in a: both are in the same array or struct
let X_DROP: u8 = 22;       // the local places since entry a, from b backwards, end if they are
                           // at d or after that in the frame
let X_CAUGHT: u8 = 24;     // who returns from one of the functions in the bits of a comes
                           // back to this one, out of the next call
let X_LEAVE: u8 = 25;      // returns from function a of `far_names`, which called this one
let X_CARRY: u8 = 26;      // a goes with that: as a reference, or what a c there keeps.
                           // b: the place where it waits

// Of linear values, which have numbers in `linears`:
let X_HOLD: u8 = 27;       // a holds one from here on
let X_EMPTY: u8 = 28;      // a holds nothing
let X_MOVED: u8 = 29;      // what a holds goes to b, or to another function. a is empty after that if c: 1
let X_ASKED: u8 = 30;      // a is used. b: its value
let X_FREE: u8 = 31;       // a has to be empty, as it gets another one
let X_OVER: u8 = 32;       // a ends, or is left if b: 1
let X_CLAIM: u8 = 33;      // what a leads to ends, and b is a field of that
let X_BOUND: u8 = 36;      // an index is checked, in a `checkfree` function if b: 1. So are calls by `d`
let X_WAITS: u8 = 35;      // the coroutine waits, so a must not hold one
let X_FILLED: u8 = 34;     // a can hold one again

// Each process writes to a part of its own.
var trace_len: i32 = 1; var args_len: i32 = 0; var trace_end: i64 = 8000000;
fn too_much() { if together { exit(AGAIN_ALONE); } if errors == 0 { error_at(sources[0].start, "the functions are too large together"); } stop_here(); }
fn add_fact(f: Fact) { if trace_len >= trace_end { too_much(); } trace[trace_len] = f; trace_len++; }
fn fact(kind: u8, a: i32, d: i64 = 0, b: i32 = 0, c: i32 = 0, start: i64 = 0) -> i32 {
    if dead { return 0; } add_fact(Fact { kind: kind, at: noted, a: a, d: d as! i32, b: b, c: if c > 0 && kind <= X_CUT { types[c].base } else { c }, start: start as! i32 });
    let id = trace_len - 1; if kind > X_LAST { barrier = id; telling = id; } return id;
}
fn note_use(from: i32) { if from == 0 || dead || trace[from].last > barrier { return; } trace[from].last = note_quiet(X_USE, from); }
// The place is read or written, which matters if an array can have got shorter since it was found.
fn note_place(from: i32) { if from != 0 && barrier > from { let k = trace[from].kind; if k == X_PARAM || k >= X_PART && k <= X_LAST { note_use(from); } } }
fn note_quiet(kind: u8, a: i32) -> i32 { let before = barrier; let id = fact(kind, a); barrier = before; return id; }
// Where the ways to a label meet. What tells nothing leaves no entry.
fn note_open(kind: u8, label: i32) { add_fact(Fact { kind: kind, at: noted, a: label }); barrier = trace_len - 1; }
var null_there: i32 = 0; var null_past: i32 = 0;       // what is null where a jump goes, and where it doesn't
fn note_jump(label: i32, inner: bool, goes_on: bool) { let before = telling; fact(X_JUMP, label, 0, if goes_on { 1 } else { 0 }, null_there, null_past); null_there = 0; null_past = 0; if inner { telling = before; } }
fn note_end(label: i32, first: i32) {
    barrier = trace_len; if first == 0 || telling < first { return; }
    add_fact(Fact { kind: X_END, at: noted, a: label, b: if dead { 1 } else { 0 } });
}

fn note_drop(first: i32, top: i64) {
    // Where nothing goes on, the ways out of the text around it tell.
    if last_local < first || dead { return; } let before = telling; fact(X_DROP, first, top, last_local); telling = before;
    while last_local >= first && trace[last_local].start >= top { last_local = trace[last_local].b; }
}

var given_from: i32[>..] = [];  // of the arguments of a call, or of results
fn note_list(kind: u8, a: i32) -> i32 { let first = args_len; if first + given_from.len > trace_end { too_much(); } for from, i in given_from { trace_args[first + i] = from; } args_len += given_from.len as i32; return fact(kind, a, 0, first, given_from.len as i32); }
fn note_global(g: i64, t: i32) -> i32 { return fact(X_GLOBAL, g as i32, 0, 0, t); }

// Whether a value of the type keeps references, itself or in its arrays. What is
// kept as a distance leads into the array or struct around it, wherever that is.
var keeps: u8[>..] = [];
recursive fn keeps_refs(t: i32) -> bool {
    if t < TY_FIRST { return false; } if keeps.len < types.len { keeps.resize(types.len, 0); }
    if keeps[t] != 0 { return keeps[t] == 2; } let c = types[t].class; keeps[t] = 1; var found = (c == C_REF || c == C_SLICE) && !is_link(t);
    if c >= C_FIXED && c <= C_LIMITED { found = keeps_refs(types[t].a); }
    if c == C_STRUCT { for f in types[t].fields..types[t].fields + types[t].field_count { if keeps_refs(fields[f].type_id) { found = true; } } }
    if c == C_ENUM { for v in types[t].fields..types[t].fields + types[t].field_count { if variants[v].payload >= 0 && keeps_refs(variants[v].payload) { found = true; } } }
    keeps[t] = if found { 2 } else { 1 }; return found;
}
