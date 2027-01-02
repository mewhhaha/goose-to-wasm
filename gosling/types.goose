// Types, their layout, and the names that are known while a function is
// compiled.
import syntax;

// Plain types, in the order of their keywords.
let TY_VOID: i32 = 0;
let TY_BOOL: i32 = 1;
let TY_VARINT: i32 = 2;
let TY_I8: i32 = 3;
let TY_I16: i32 = 4;
let TY_I32: i32 = 5;
let TY_I64: i32 = 6;
let TY_U8: i32 = 7;
let TY_U16: i32 = 8;
let TY_U32: i32 = 9;
let TY_U64: i32 = 10;
let TY_F32: i32 = 11;
let TY_F64: i32 = 12;
let TY_NULL: i32 = 13;
let TY_POINTER: i32 = 14;    // an address in memory
let TY_EMPTY: i32 = 15;      // of []
let TY_FIRST: i32 = 16;

let C_PLAIN: u8 = 0;
let C_REF: u8 = 1;
let C_SLICE: u8 = 2;
let C_FIXED: u8 = 3;         // T[n]
let C_GROW: u8 = 4;          // T[>..], and every other array with a length
let C_LIMITED: u8 = 5;       // T[..n]: a length, then room for n
let C_STRUCT: u8 = 6;
let C_ENUM: u8 = 7;
let C_NUMBER: u8 = 8;       // what a type parameter like `i64 N` stands for: count

struct Type {
    class: u8, optional: bool = false,
    fixed: bool = false,          // what it leads to is only read through it
    base: i32 = -1,               // the same type without any `const`
    flat: bool = true,            // a value of it is held in variables, not in memory
    owner: bool = false,          // has growable arrays in it
    root: bool = false,           // is given to blocks as the place that it is
    links: bool = false,          // has references that are kept as distances, for arrays see `has_links`
    plain_default: bool = true,   // is zero when nothing is said
    a: i32 = -1,                  // of what
    count: i64 = 0, def: i32 = -1, arguments: i32 = -1,
    size: i64 = 0, fields: i32 = 0, field_count: i32 = 0, leaves: i32 = 0, leaf_count: i32 = 0,
    linear: bool = false, padded: bool = false, twin: i32 = -1,      // a reference or slice that has to be given away, and the same type without that
    index: i32 = 0,               // of a number that is an index: its array, see `index_type`
    kept: u8 = 0,                 // how the language's bytes have it, see `kept_type`
    tokens: bool = false,       // an array of linear integers
    holds: i32 = 0, keeps: bool = false,       // how many linear fields a struct has, and whether it has arrays with more
    coro: i32 = -1,               // of the frame of a coroutine: its number in `coros`
    next: i32 = -1, printer: i32 = -2, number: i64 = 0,       // number: for messages; printer: the function that prints it, if it can hold itself; -2: not known
}
struct Field { fixed: u8 = 0, name: i32, type_id: i32, offset: i64, leaf: i32, init: i32, alias: i32, linear: i32 = -1 }     // linear: how many linear ones are before it, if it is one or holds some
// The plain values that a flat type consists of. `alias` says which stores can
// change one in memory.
struct Leaf { type_id: i32, offset: i32, alias: i32, to: i32 = -1 }     // to: what a reference leads to
// Room for lists while a function that calls itself makes them.
var work: i32[>..] = [];

// Alias classes: memory that may be the same place. A field of a struct has its
// own, as have the elements of a plain type, and what a reference to a plain
// type leads to.
let ALIAS_FIXED: i32 = 0;         // never changes
let ALIAS_ELEMENT: i32 = 16;
let ALIAS_REFERENCE: i32 = 32;
let ALIAS_ANY: i32 = 48;
let ALIAS_FIELDS: i32 = 64;

fn plain_size(t: i32) -> i64 {
    if t == TY_BOOL || t == TY_I8 || t == TY_U8 { return 1; }
    if t == TY_I16 || t == TY_U16 { return 2; }
    if t == TY_I32 || t == TY_U32 || t == TY_F32 { return 4; }
    return if t == TY_VOID { 0 } else { 8 };
}
fn types_start() {
    for i in 0..1024 { all.type_heads[i] = -1; all.text_heads[i] = -1; } for i in 0..256 { all.list_heads[i] = -1; } all.alias_count = ALIAS_FIELDS; all.types_ready = 0x7fffffff;
    for i in 0..TY_FIRST {
        let first = leaves.len as i32;
        if i != TY_VOID { leaves.push(Leaf { i, 0, ALIAS_ELEMENT + i }); }
        types.push(Type { class: C_PLAIN, base: i, size: plain_size(i), leaves: first, leaf_count: if i == TY_VOID { 0 } else { 1 } });
    }
}
inline fn is_integer(t: i32) -> bool { return t >= TY_VARINT && t <= TY_U64; }
inline fn is_float(t: i32) -> bool { return t == TY_F32 || t == TY_F64; }
inline fn is_signed(t: i32) -> bool { return t <= TY_I64; }
inline fn is_plain(t: i32) -> bool { return t < TY_FIRST; }
inline fn class_at(t: i32) -> u8 { return types[t].class; }
// An array whose elements have arrays: their bytes are in a second part of its
// room, behind the one for the elements. The fourth number says where that is free.
// An array type can be older than the fields of its elements.
recursive fn has_links(t: i32) -> bool { let c: const Type& = types[t]; return if c.class == C_FIXED || c.class == C_GROW || c.class == C_LIMITED { has_links(c.a) || is_link(c.a) } else { c.links }; }
inline fn is_packed(t: i32) -> bool { return types[t].class == C_GROW && types[types[t].a].owner; }
let PACKED_END: i64 = 24;
fn is_array(t: i32) -> bool { let c = types[t].class; return c >= C_SLICE && c <= C_LIMITED; }

fn known_type(t: Type, bucket: i64) -> i32 {
    var id = all.type_heads[bucket]; fence();
    while id >= 0 {
        let o: const Type& = types[id];
        if o.class == t.class && o.a == t.a && o.count == t.count && o.def == t.def && o.arguments == t.arguments && o.optional == t.optional && o.fixed == t.fixed && o.linear == t.linear && o.index == t.index && o.kept == t.kept && o.tokens == t.tokens { return id; }
        id = o.next;
    }
    return -1;
}
fn bucket_of(t: Type) -> i64 { return (t.class * 7 + t.a * 31 + t.count * 17 + t.def * 101 + t.arguments * 13 + (if t.optional { 1 } else { 0 }) + (if t.fixed { 2 } else { 0 }) + (if t.linear { 4 } else { 0 }) + t.index * 7 + t.kept * 11) & 1023; }
// A new one is -1 - its number, and the tables are locked until it is complete.
fn find_type(t: Type) -> i32 {
    let bucket = bucket_of(t);
    var id = known_type(t, bucket); if id >= 0 && id < all.types_ready { fence(); return id; }
    lock(); id = known_type(t, bucket); if id >= 0 { unlock(); return id; }
    var one = t; one.next = all.type_heads[bucket]; if one.base < 0 { one.base = types.len as i32; } types.push(one); id = (types.len - 1) as i32; fence(); all.type_heads[bucket] = id;
    return -1 - id;
}
inline fn base_of_type(t: i32) -> i32 { return types[t].base; }
inline fn alike(a: i32, b: i32) -> bool { return a == b || a >= 0 && b >= 0 && types[a].base == types[b].base; }
recursive fn reference_to(a: i32, optional: bool, fixed: bool = false) -> i32 {
    let base = if fixed || types[a].base != a { reference_to(types[a].base, optional) } else { -1 };
    let id = find_type(Type { class: C_REF, optional: optional, fixed: fixed, base: base, a: a, size: 8 });
    if id >= 0 { return id; }
    let n = -1 - id; types[n].leaves = leaves.len as i32; types[n].leaf_count = 1;
    leaves.push(Leaf { n, 0, ALIAS_ELEMENT + TY_POINTER, a }); unlock(); return n;
}
recursive fn slice_of(a: i32, fixed: bool = false) -> i32 {
    let base = if fixed || types[a].base != a { slice_of(types[a].base) } else { -1 };
    let id = find_type(Type { class: C_SLICE, fixed: fixed, base: base, a: a, size: 16 });
    if id >= 0 { return id; }
    let n = -1 - id; types[n].leaves = leaves.len as i32; types[n].leaf_count = 2;
    leaves.push(Leaf { TY_POINTER, 0, ALIAS_ELEMENT + TY_POINTER, a }); leaves.push(Leaf { TY_I64, 8, ALIAS_ELEMENT + TY_I64 }); unlock(); return n;
}
fn linear_of(t: i32) -> i32 {
    if types[t].linear { return t; } var one = types[t]; one.linear = true; one.twin = t; one.number = 0; let id = find_type(one); if id >= 0 { return id; } unlock(); return -1 - id;
}
fn of_tokens(t: i32) -> i32 { var one = types[t]; one.tokens = true; one.number = 0; let id = find_type(one); if id >= 0 { return id; } unlock(); return -1 - id; }
// Whether it has arrays with linear values, or is one.
recursive fn gathers(t: i32) -> bool { if t < TY_FIRST { return false; } let c: const Type& = types[t]; return if c.class >= C_FIXED && c.class <= C_LIMITED { c.tokens || types[c.a].linear || types[c.a].holds > 0 || gathers(c.a) } else { c.keeps }; }
// `varint`, `T&<varint>`, `T[varint]`, `T[u64]` and `E..` are in memory like i64, a
// distance of 64 bits, `T[]` and `E`. Only what makes bytes of them, or the other way
// round, knows better: from `kept`.
let KEPT_VARINT: u8 = 1; let KEPT_U64: u8 = 2; let KEPT_EACH: u8 = 3;       // the last: an enum whose values have the size that they need
fn count_type(count: i64) -> i32 { let id = find_type(Type { class: C_NUMBER, count: count }); if id >= 0 { return id; } unlock(); return -1 - id; }
fn kept_type(t: i32, kept: u8) -> i32 {
    if types[t].kept == kept { return t; } var one = types[t]; one.kept = kept; one.number = 0; let id = find_type(one); if id >= 0 { return id; } unlock(); return -1 - id;
}
// Values of different sizes are further apart in memory than in the language's bytes, so a
// distance to one has 64 bits. `KEPT_BITS` and more: how many bytes it has there.
let KEPT_BITS: u8 = 8;
recursive fn varies(t: i32) -> bool {
    let c = types[t]; if t < TY_FIRST { return false; } if c.class == C_GROW || c.kept == KEPT_VARINT || c.kept == KEPT_EACH { return true; } if c.class == C_FIXED || c.class == C_LIMITED { return varies(c.a); }
    if c.class != C_STRUCT && c.class != C_ENUM { return false; } if c.arguments >= 0 { for i in 0..type_lists[c.arguments] { if varies(type_lists[c.arguments + 1 + i]) { return true; } } } return varies_there(c.def);
}
// From the text, since this is asked before a type is complete.
var looked_into: i64[>..] = [];
recursive fn varies_there(g: i64) -> bool {
    if globals[g].varies == 0 && !contains(looked_into, g) {
        looked_into.push(g); let outer = here; here = globals[g].space; var yes = false;
        if globals[g].kind == G_ALIAS { yes = varies_written(globals[g].type_node); } else if globals[g].kind == G_STRUCT { yes = varies_within(globals[g].first); } else if globals[g].kind == G_ENUM { var v: i64 = globals[g].first; while v >= 0 { if nodes[v].b >= 0 && varies_within(nodes[v].b) { yes = true; } v = nodes[v].next; } }
        here = outer; looked_into.pop(); globals[g].varies = if yes { 2 } else { 1 };
    }
    return globals[g].varies == 2;
}
recursive fn varies_within(first: i64) -> bool { var f = first; while f >= 0 { if nodes[f].b >= 0 && (nodes[f].flags & F_PADDING) == 0 && varies_written(nodes[f].b) { return true; } f = nodes[f].next; } return false; }
recursive fn varies_written(node: i64) -> bool {
    let n = nodes[node]; if n.kind == N_TPRIM || n.kind == N_TREF { return n.op == K_BOOL + 1; }
    if n.kind == N_TARRAY { return n.op != A_SLICE && (n.op != A_FIXED && !(n.op == A_LIMITED && n.b >= 0) || varies_written(n.a)); }
    if n.kind != N_TNAME { return false; } if n.a >= 0 { return varies_written(n.a); } if n.c > 0 { return true; }
    var a: i64 = n.b; while a >= 0 { if varies_written(a) { return true; } a = nodes[a].next; } let g = find_type_named(n.name); return g >= 0 && varies_there(g);
}
fn grow_of(a: i32) -> i32 { return grow_to(a, 0); }
// `limit`: the longest that the type of the length allows, 0 for as long as
// there is room, -1 if a third number in the array says it.
recursive fn grow_to(a: i32, limit: i64) -> i32 {
    let base = if types[a].base != a { grow_to(types[a].base, limit) } else { -1 };
    let id = find_type(Type { class: C_GROW, flat: false, owner: true, base: base, a: a, count: limit, size: if types[a].owner { 32 } else if limit < 0 { 24 } else { 16 } });
    if id >= 0 { return id; }
    // The alias class of the length.
    types[-1 - id].def = -1; if base >= 0 { types[-1 - id].fields = types[base].fields; } else { types[-1 - id].fields = all.alias_count; all.alias_count++; } unlock(); return -1 - id;
}
recursive fn array_of(a: i32, class: u8, count: i64) -> i32 {
    let base = if types[a].base != a { array_of(types[a].base, class, count) } else { -1 };
    let id = find_type(Type { class: class, flat: false, base: base, owner: types[a].owner, plain_default: class == C_LIMITED || types[a].plain_default, a: a, count: count,
        size: count * types[a].size + (if class == C_LIMITED { 8 } else { 0 }) });
    if id >= 0 { return id; }
    if base >= 0 { types[-1 - id].fields = types[base].fields; } else { types[-1 - id].fields = all.alias_count; all.alias_count++; } spoil(-1 - id); unlock(); return -1 - id;
}

// ---- names ----------------------------------------------------------------

let V_NONE: u8 = 0;
let V_VALUE: u8 = 1;      // a: the operation that makes it
let V_LEAVES: u8 = 2;     // a: first of the operations in `parts`
let V_SLOTS: u8 = 3;      // a: first variable
let V_MEMORY: u8 = 4;     // a: address, plus offset
let V_TYPE: u8 = 5;
let V_LAMBDA: u8 = 6;     // a: node, offset: the frame it was written in, alias: where there
let V_FUNCTION: u8 = 7;   // a: name
let V_ACCESS: u8 = 9;     // of `const for`: a: name of a field
let V_VARIANT: u8 = 10;   // of `const for`: a: name of a variant of type_id
// `fixed`: whether a place may be written: 1: no, 2: only as a whole,
// 3: no, but what the distance there leads to may be, from BY_PARAM on: if the argument with that number may be, from BY_RESULT on: if
// what the call in `from_calls` with that number gave may be.
let BY_PARAM: u8 = 4; let BY_RESULT: u8 = 130;
struct Val { kind: u8 = 0, flex: bool = false, inverse: bool = false, fixed: u8 = 0, type_id: i32 = 0, a: i32 = -1, alias: i32 = 0, offset: i64 = 0, from: i32 = 0, linear: i32 = 0, index: i32 = 0, lent: bool = false }     // lent: a reference, held as the place that it leads to, index: the array whose index it is, linear: its number in `linears` if it has to be given away, inverse: `~` of a constant that adapts, from: where a reference or place comes from, in `trace`

// A name in a function. `frame` tells an expanded function's own names from
// those of its caller.
struct Var { name: i32, previous: i32, frame: i32, mutable: bool, val: Val, sealed: bool = false, bit: u8 = 0, once: bool = false, open: bool = false, guarding: i32 = 0, listed: i32 = -1, stretch: i32 = 0, lent: bool = false, key: i32 = 0 }     // lent: see Val, sealed: gets no other value, bit: 1 + its bit in `given_all` if that comes later, once: only one, open: its type still depends on a call, guarding: what has to be there still when it is used, listed: the `yield` that said which answers it can hold, stretch: it can only be used in that one of a coroutine
var vars: Var[>..] = [];
var with_stops: bool = false; var last_key: i32 = 0;   // for a debugger: see stops.goose
var locals: i32[>..] = [];     // by name: the last variable with it, or -1
var frame: i32 = 0;            // of the text being compiled
var here: i32 = -1;            // the namespace of that text

fn find_var(name: i32) -> i64 {
    return if name < 0 || name >= locals.len { -1 } else { seen_var(locals[name]) };
}
// That variable, or the one it hides, if the text here can name it.
fn seen_var(first: i32) -> i64 {
    var v = first;
    while v >= 0 && (vars[v].frame != frame || scope >= 0 && is_hidden(v)) { v = vars[v].previous; }
    return v;
}
// A block does not see what was declared behind it, by the time that it runs.
struct Scope { from: i32, to: i32, parent: i32 }
struct Written { at: i32, scope: i32, loops: i32, hidden: i32 }
// The loops and functions around what runs a block, which it can't leave. They
// can belong to the same function as the block.
struct Hidden { from: i32, to: i32, parent: i32 }
var hidings: Hidden[>..] = []; var hidden: i32 = -1;
fn hide_loops(v: Val) {
    if v.alias == 0 { return; } let w = written_blocks[v.alias - 1]; if loops.len == w.loops { hidden = w.hidden; return; }
    hidings.push(Hidden { w.loops, loops.len as i32, w.hidden }); hidden = (hidings.len - 1) as i32;
}
var scopes: Scope[>..] = [];
var scope: i32 = -1;               // of the block that runs
var written_blocks: Written[>..] = [];
fn is_hidden(v: i32) -> bool { var s = scope; while s >= 0 { if v >= scopes[s].from && v < scopes[s].to { return true; } s = scopes[s].parent; } return false; }
fn lambda(node: i64) -> Val { written_blocks.push(Written { vars.len as i32, scope, loops.len as i32, hidden }); return Val { kind: V_LAMBDA, a: node as i32, alias: written_blocks.len as i32, offset: frame }; }
fn scope_of(v: Val) -> i32 { if v.alias == 0 { return -1; } let w = written_blocks[v.alias - 1]; scopes.push(Scope { w.at, vars.len as i32, w.scope }); return (scopes.len - 1) as i32; }
fn declare_var(name: i32, val: Val, mutable: bool) {
    if name >= locals.len { locals.resize(names.len, -1); }
    vars.push(Var { name: name, previous: locals[name], frame: frame, mutable: mutable, val: val, key: last_key + 1 }); last_key++; if linear_used { let v .= vars[vars.len - 1].val; v.linear = 0; if v.kind != V_TYPE && v.type_id >= 0 && types[v.type_id].linear { v.type_id = types[v.type_id].twin; } }
    locals[name] = (vars.len - 1) as i32; if !together && val.type_id >= 0 { note_variable(name, val); }
}
fn leave_scope(mark: i64) {
    if linear_used && !dead && vars.len > mark { end_vars(mark); }
    while vars.len > mark { let v = vars.pop(); locals[v.name] = v.previous; }
    while watched.len > 0 && watched[watched.len - 1].owner >= mark { slots[watched.pop().slot].bit = 0; }
}
fn find_type_named(name: i32) -> i64 { let g = find_global(name); return if g >= 0 && names[globals[g].name].type_too >= 0 { names[globals[g].name].type_too } else { g }; }
// The declaration that a written name means: in its own namespace first.
fn find_global(name: i32) -> i64 {
    if name < 0 { return -1; }
    if names[name].plain >= 0 { return names[names[name].plain].global; }
    if here >= 0 { let inner = qualify(here, name); if names[inner].global >= 0 { return names[inner].global; } }
    return names[name].global;
}
fn find_functions(name: i32) -> i32 {
    if name < 0 { return -1; }
    if names[name].plain >= 0 { return names[names[name].plain].fns; }
    if here >= 0 { let inner = qualify(here, name); if names[inner].fns >= 0 { return names[inner].fns; } }
    return names[name].fns;
}
// Text that is never reached can have parts without a value.
var needed: i32 = -1;              // the closure whose result type has to be known first; no errors until then
var even_dead: bool = false;     // what never runs is looked at too
fn node_error(node: i64, message: const u8[:]) { if (!dead || even_dead) && needed < 0 { let at = nodes[node].at; if !together { add_stack(); } error_at(if at < 0 { max(noted, 0) } else { at }, message); } else if also_said.len > 0 { say_no_more(); } }
fn node_error(node: i64, message: const u8[:], name: i64) {
    var s: u8[>..] = []; s.append(message); s.append(" `"); s.append(name_text(name)); s.append("`"); node_error(node, s);
}

// ---- from syntax to types -------------------------------------------------

// The value of a size in a type, and of what it is made of.
struct Worth { value: i64, type_id: i32 = TY_I64, flex: bool = true }
fn cut_to(v: i64, t: i32) -> i64 {
    if t == TY_I64 || t == TY_U64 || !is_integer(t) { return v; } let bits = bits_of_type(t);
    return if is_signed(t) { v << 64 - bits >> 64 - bits } else { v & (1 << bits) - 1 };
}
recursive fn size_value(node: i64) -> i64 { let size = worth(node).value; if size < 0 { node_error(node, "a size can't be negative"); return 0; } return size; }
var open_sizes: i64[>..] = [];      // globals whose values are being worked out
fn open_value(g: i64) {
    if contains(open_sizes, g) { error_at(name_place(globals[g].at, globals[g].name), str("this global needs its own value: `", name_text(globals[g].name), "`")); stop_here(); } open_sizes.push(g);
}
// The length of an array (or what it has room for) that its type or what it starts with tells.
recursive fn fixed_length(node: i64, whole: bool) -> i64 {
    let n = nodes[node]; if n.kind == N_ARRAY && !whole { return if n.c >= 0 { size_value(n.c) } else { var count = 0; var e: i64 = n.b; while e >= 0 { count++; e = nodes[e].next; } count }; }
    if n.kind == N_STRING && !whole { return n.b; } if n.kind != N_NAME { return -1; }
    let v = find_var(n.name); if v >= 0 { let t = vars[v].val.type_id; if t < 0 { return -1; } let c = if types[t].class == C_REF { types[types[t].a] } else { types[t] }; return if c.class == C_FIXED || whole && c.class == C_LIMITED { c.count } else { -1 }; }
    let g = find_global(n.name); if g < 0 { return -1; } let t: i64 = globals[g].type_node;
    if t >= 0 {
        if nodes[t].kind != N_TARRAY || nodes[t].b < 0 || nodes[t].op != A_FIXED && (!whole || nodes[t].op != A_LIMITED) { return -1; }
        let own = -1 - g; if contains(open_sizes, own) { open_sizes.push(g); open_value(g); } open_sizes.push(own); let size = size_value(nodes[t].b); open_sizes.pop(); return size;
    }
    if globals[g].value < 0 || contains(open_sizes, g) { return -1; } open_sizes.push(g); let count = fixed_length(globals[g].value, whole); open_sizes.pop(); return count;
}
recursive fn worth(node: i64) -> Worth {
    let n = nodes[node];
    if n.kind == N_INT { return Worth { n.value, if (n.flags & F_WIDE) != 0 { TY_U64 } else { TY_I64 } }; }
    if n.kind == N_NAME {
        let v = find_var(n.name); if v >= 0 && vars[v].val.kind == V_VALUE && is_plain(vars[v].val.type_id) { return Worth { constant_of(vars[v].val.a, node), vars[v].val.type_id, vars[v].val.flex }; }
        if v >= 0 { node_error(node, "a size needs a constant, which this local name is not:", n.name); return Worth { 1 }; }
        let g = find_global(n.name); if g >= 0 && globals[g].value >= 0 { if globals[g].kind != G_CONST || globals[g].moves { node_error(node, "a size needs a constant, which this can't be as it changes:", n.name); }
            if globals[g].size_type < 0 {
                if contains(open_sizes, g) { node_error(node, "this size needs itself"); return Worth { 0 }; } open_sizes.push(g);
                var w = worth(globals[g].value); if globals[g].type_node >= 0 { let t = type_of(globals[g].type_node); w = Worth { cut_to(w.value, t), t, false }; } open_sizes.pop();
                globals[g].size = w.value; globals[g].size_flex = w.flex; fence(); globals[g].size_type = w.type_id;
            }
            fence(); return Worth { globals[g].size, globals[g].size_type, globals[g].size_flex };
        }
    }
    if n.kind == N_MEMBER && (n.name == W_LEN || n.name == W_CAP) { let count = fixed_length(n.a, n.name == W_CAP); if count >= 0 { return Worth { count }; } }
    if n.kind == N_UNARY && (n.op == T_SUB || n.op == T_INV) { let a = worth(n.a); if n.op == T_SUB && a.type_id == TY_U64 && a.flex && -a.value == a.value { return Worth { a.value }; } return Worth { cut_to(if n.op == T_SUB { -a.value } else { ~a.value }, a.type_id), a.type_id, a.flex }; }
    if n.kind == N_BINARY {
        var a = worth(n.a); let b = worth(n.b); let bits = bits_of_type(a.type_id) - 1;
        if n.op == T_SHL { a.value = cut_to(a.value << (b.value & bits), a.type_id); return a; }
        if n.op == T_SHR { a.value = if a.type_id == TY_U64 { (a.value as! u64 >> (b.value & bits) as! u64) as! i64 } else { a.value >> (b.value & bits) }; return a; }
        var t = if a.flex && !b.flex { b.type_id } else if b.flex && !a.flex { a.type_id } else if a.type_id == TY_U64 || b.type_id == TY_U64 { TY_U64 } else { joined_type(a.type_id, b.type_id) };
        if t >= 0 {
            let r = Worth { 0, t, a.flex && b.flex };
            if n.op == T_ADD { return with_value(r, a.value + b.value); } if n.op == T_SUB { return with_value(r, a.value - b.value); } if n.op == T_MUL { return with_value(r, a.value * b.value); }
            if n.op == T_AND { return with_value(r, a.value & b.value); } if n.op == T_OR { return with_value(r, a.value | b.value); } if n.op == T_XOR { return with_value(r, a.value ^ b.value); }
            if (n.op == T_DIV || n.op == T_MOD) && b.value != 0 {
                if t == TY_U64 { let x = a.value as! u64; let y = b.value as! u64; return with_value(r, (if n.op == T_DIV { x / y } else { x % y }) as! i64); }
                if b.value == -1 { return with_value(r, if n.op == T_DIV { -a.value } else { 0 }); } return with_value(r, if n.op == T_DIV { a.value / b.value } else { a.value % b.value });
            }
        }
    }
    if n.kind == N_CAST { let t = type_of(n.b); return Worth { cut_to(worth(n.a).value, t), t, false }; }
    node_error(node, "this size is not constant"); return Worth { 0 };
}
fn with_value(r: Worth, value: i64) -> Worth { return Worth { cut_to(value, r.type_id), r.type_id, r.flex }; }
struct Pool { path: i32, base: i64 = 0, global_type: i32 = 0 }      // path: a list: a global, then names of fields
recursive fn type_of(node: i64) -> i32 {
    if (nodes[node].flags & F_LINEAR) == 0 { return written_as(node); } let t = written_as(node); let c = types[t].class;
    if c == C_SLICE && types[types[t].a].holds > 0 { node_error(node, "a slice whose elements hold linear values can't be linear itself"); } if c == C_REF || c == C_SLICE { return linear_of(t); } if c != C_STRUCT && !is_integer(t) { node_error(node, "only a reference, a slice, a struct or an integer can be linear"); } return t;
}
// `u32 in nodes` and `u32 upto nodes`: numbers of a type of their own, but only
// where a type is written. A value is a plain number that says in `index` what it is
// an index of: twice the number of a list with the array, 1 more with `upto`.
fn index_type(node: i64) -> i32 {
    let n = nodes[node]; let t = (n.op - K_BOOL + 1) as i32; if t < TY_U8 || t > TY_U64 || n.op == K_BOOL + 1 { node_error(node, "the type of an index is u8, u16, u32 or u64"); return TY_I64; }
    let from = work.len; var p: i64 = n.a; while nodes[p].kind == N_MEMBER { work.push(nodes[p].name); p = nodes[p].a; }
    let g = find_global(nodes[p].name); if g < 0 || globals[g].kind > G_CONST { work.resize(from); node_error(node, "this needs the array of a global variable:", nodes[p].name); return t; }
    work.push(g as i32); var i = from; var k = work.len - 1; while i < k { let one = work[i]; work[i] = work[k]; work[k] = one; i++; k--; } let path = find_list(work[from..]); work.resize(from);
    return index_with(t, path * 2 + 2 + (if (n.flags & F_VAR) != 0 { 1 } else { 0 }));
}
// Where the array of an index is, and its class.
fn index_array(index: i32, g: i32&, offset: i32&) -> u8 {
    let list = (index - 2) / 2; g = type_lists[list + 1]; offset = 0; var t = globals[g].resolved; if t < 0 { return 0; }
    for i in 1..type_lists[list] { let f = if types[t].class == C_STRUCT { find_field(t, type_lists[list + 1 + i]) } else { -1 }; if f < 0 { return 0; } offset += fields[f].offset as! i32; t = fields[f].type_id; } return types[t].class;
}
fn index_with(t: i32, index: i32) -> i32 {
    if index == 0 { return t; } let id = find_type(Type { class: C_PLAIN, base: t, plain_default: false, size: types[t].size, leaves: types[t].leaves, leaf_count: 1, index: index }); if id >= 0 { return id; } unlock(); return -1 - id;
}
inline fn number_type(t: i32) -> i32 { return if t >= TY_FIRST && types[t].class == C_PLAIN { types[t].base } else { t }; }
// What the numbers in an array, or behind a reference, are indexes of.
fn index_in(t: i32) -> i32 { var s = t; while s >= TY_FIRST && types[s].class >= C_REF && types[s].class <= C_LIMITED { s = types[s].a; } return if s < 0 { 0 } else { types[s].index }; }
// A number below a length is also one that can be as large.
fn index_fits(from: i32, to: i32) -> bool { return from == to || from > 0 && from + 1 == to && (to & 1) == 1; }
fn index_of_both(a: i32, b: i32) -> i32 { return if index_fits(a, b) { b } else if index_fits(b, a) { a } else { 0 }; }
recursive fn written_as(node: i64) -> i32 {
    let n = nodes[node];
    if n.kind == N_TPRIM && n.a >= 0 { return index_type(node); }
    if n.kind == N_TPRIM { return if n.op == K_BOOL + 1 { kept_type(TY_I64, KEPT_VARINT) } else { (n.op - K_BOOL + 1) as i32 }; }
    if n.kind == N_TREF {
        let a = type_of(n.a); if types[a].linear { node_error(node, "a reference to a linear value only looks at it, so its type is the one without `linear`"); } let optional = (n.flags & F_OPTIONAL) != 0; let fixed = (n.flags & F_CONST) != 0; if n.op == 0 { return if types[a].class == C_REF { reference_to(types[a].a, optional || types[a].optional, fixed || types[a].fixed) } else { reference_to(a, optional, fixed) }; }
        var pool: i32 = -1; let said: i64 = if n.op == K_BOOL + 1 { 8 } else { plain_size(n.op - K_BOOL + 1) };
        if n.c >= 0 { let from = work.len; let g = find_global(nodes[n.c].name); if g < 0 || globals[g].kind > G_CONST { node_error(node, "a pool is a global variable, and there is none called:", nodes[n.c].name); return TY_I64; } work.push(g as i32); var p: i64 = nodes[n.c].next; while p >= 0 { work.push(nodes[p].name); p = nodes[p].next; } let path = find_list(work[from..]); work.resize(from); lock(); for q, i in pools { if q.path == path { pool = i as i32; } } if pool < 0 { pool = pools.len as i32; pools.push(Pool { path: path }); all.pools_open++; } unlock(); }
        let width: i64 = if pool < 0 && said < 8 && varies(a) { 8 } else { said };
        let id = find_type(Type { class: C_REF, optional: optional, fixed: fixed, a: a, count: width, def: pool, flat: false, size: width }); let link = if id >= 0 { id } else { unlock(); -1 - id }; return if n.op == K_BOOL + 1 { kept_type(link, KEPT_VARINT) } else if said < width { kept_type(link, KEPT_BITS + said as! u8) } else { link };
    }
    if n.kind == N_TARRAY {
        let a = type_of(n.a); if linear_used && (n.op == A_FIXED || n.op == A_VAR) && (types[a].linear || types[a].holds > 0 || gathers(a) || is_marked(n.a)) { node_error(node, "linear values come into and out of an array with `push` and `pop`, so it can't have a fixed length"); }
        if n.op == A_SLICE { return slice_of(a, (n.flags & F_CONST) != 0); }
        if n.op == A_FIXED { return array_of(a, C_FIXED, size_value(n.b)); }
        if n.op == A_LIMITED && n.b >= 0 && !types[a].owner { let t = array_of(a, C_LIMITED, size_value(n.b)); return if linear_used && is_marked(n.a) && is_integer(a) { of_tokens(t) } else { t }; }
        var t = grow_to(a, n.value); if linear_used && is_marked(n.a) && is_integer(a) { t = of_tokens(t); } return if n.c > 0 { kept_type(t, n.c as! u8) } else { t };
    }
    if n.kind == N_TNAME || n.kind == N_NAME {
        if n.kind == N_TNAME && n.a >= 0 { let t = type_of(n.a); let v = if types[t].class == C_ENUM { find_variant(t, n.name) } else { -1 }; if v < 0 { let early = early_payload(t, n.name); if early >= 0 { return early; } no_variant(node, t, n.name); return TY_I64; } return variant_type(t, v); }
        var v = find_var(n.name); while v >= 0 && vars[v].val.kind != V_TYPE && vars[v].val.kind != V_VARIANT { v = seen_var(vars[v].previous); }
        if v >= 0 && vars[v].val.kind == V_TYPE { return vars[v].val.type_id; }
        if v >= 0 && vars[v].val.kind == V_VALUE && find_type_named(n.name) < 0 { node_error(node, str("`", name_text(n.name), "` is a value, not a type")); return TY_I64; }
        if v >= 0 && vars[v].val.kind == V_VARIANT { let t = vars[v].val.type_id; return variant_type(t, find_variant(t, vars[v].val.a)); }
        let g = find_type_named(n.name);
        if g < 0 { unknown_type(node, n.name); return TY_I64; }
        let t = global_type(g, if n.kind == N_TNAME { n.b } else { n.a }); if n.kind == N_TNAME && n.c > 0 && types[t].class != C_ENUM { node_error(node, str("`", name_text(n.name), "` has no variable mode (.. applies to enums)")); } return if n.kind == N_TNAME && n.c > 0 && types[t].class == C_ENUM { kept_type(t, KEPT_EACH) } else { t };
    }
    node_error(node, "this type is not supported"); return TY_I64;
}
// The type that a declaration makes with the given type arguments.
recursive fn global_type(g: i64, written: i64) -> i32 { let t = declared_type(g, written); return if coroutines { needs_frame(t) } else { t }; }
recursive fn declared_type(g: i64, written: i64) -> i32 {
    if globals[g].generics < 0 && globals[g].resolved >= 0 && globals[g].resolved < all.types_ready { fence(); return globals[g].resolved; }
    if globals[g].kind == G_ALIAS {
        if contains(open_aliases, g) { error_at(name_place(globals[g].at, globals[g].name), str("type alias cycle involving: ", name_text(globals[g].name))); stop_here(); }
        let outer = here; let outer_frame = frame; here = globals[g].space; frame = -0x40000000 - g as i32; open_aliases.push(g); let t = type_of(globals[g].type_node); open_aliases.pop(); here = outer; frame = outer_frame; globals[g].resolved = t; return t;
    }
    if globals[g].kind != G_STRUCT && globals[g].kind != G_ENUM { error_at(globals[g].at, "this is not a type"); return TY_I64; }
    // Type arguments: a list, found again if it was used before.
    var arguments: i32 = -1; let from = work.len;
    if globals[g].generics >= 0 {
        var a = written; while a >= 0 { let t = type_of(a); work.push(t); a = nodes[a].next; }
        arguments = find_list(work[from..]);
    }
    let given = work.len - from; work.resize(from); return type_with(g, arguments, given);
}
var open_aliases: i64[>..] = []; var open_types: i64 = 0; var opening: i32[>..] = [];      // types that are being laid out
recursive fn type_with(g: i64, arguments: i32, given: i64) -> i32 { let t = made_type(g, arguments, given); return if coroutines { needs_frame(t) } else { t }; }
recursive fn made_type(g: i64, arguments: i32, given: i64) -> i32 {
    let id = find_type(Type { class: if globals[g].kind == G_ENUM { C_ENUM } else { C_STRUCT }, def: g as i32, arguments: arguments });
    if id >= 0 { return id; }
    let t = -1 - id; if arguments < 0 { globals[g].resolved = t; } open_types++; if open_types > 150 { error_at(globals[g].at, "this type has no end: it needs itself with other types, again and again"); stop_here(); }
    let mark = vars.len; let outer = here; let outer_frame = frame; here = globals[g].space; frame = -1 - t;
    var p = globals[g].generics; var i = 0;
    while p >= 0 && i < given { declare_var(nodes[p].name, Val { kind: V_TYPE, type_id: type_lists[arguments + 1 + i] }, false); p = nodes[p].next; i++; }
    opening.push(t); if globals[g].kind == G_STRUCT { lay_out(t, globals[g].first, 0); } else { lay_out_enum(t, globals[g].first); } if globals[g].coro >= 0 && !waits_for_frame() { lay_out_frame(t, g, arguments); } opening.pop(); spoil(t);
    // `E..` in the text of E itself was made before its parts were known.
    if types[t].class == C_ENUM { var whole = types[t]; whole.kept = KEPT_EACH; let each = known_type(whole, bucket_of(whole)); if each >= 0 { whole.next = types[each].next; whole.number = types[each].number; whole.printer = types[each].printer; types[each] = whole; } }
    leave_scope(mark); here = outer; frame = outer_frame; open_types--; unlock();
    return t;
}
// `E` and `E..`, which only differ in their bytes.
fn same_enum(a: i32, b: i32) -> bool { let x: const Type& = types[a]; let y: const Type& = types[b]; return x.class == C_ENUM && y.class == C_ENUM && x.def == y.def && x.arguments == y.arguments; }
fn known_list(list: const i32[:], bucket: i64) -> i32 {
    var at = all.list_heads[bucket]; fence(); while at >= 0 { if type_lists[at] == list.len && type_lists[at + 1..at + 1 + list.len] == list { return at; } at = list_next[at]; } return -1;
}
fn find_list(list: const i32[:]) -> i32 {
    var h = list.len; for t in list { h = h * 31 + t; }
    let bucket = h & 255; var at = known_list(list, bucket); if at >= 0 { return at; } lock(); at = known_list(list, bucket); if at >= 0 { unlock(); return at; }
    let made = type_lists.len as i32; type_lists.push(list.len as i32); type_lists.append(list);
    list_next.resize(type_lists.len, -1); list_next[made] = all.list_heads[bucket]; fence(); all.list_heads[bucket] = made; unlock(); return made;
}
// Fields follow each other without gaps. Types of fields come first, since
// they can add fields and leaves of their own.
// `const` in front of a type that is no reference: what is inside stays.
fn is_const_type(node: i64) -> bool { let n = nodes[node]; return (n.flags & F_CONST) != 0 && n.kind != N_TREF && !(n.kind == N_TARRAY && n.op == A_SLICE); }
// One that is only written where its struct is made: its size could change.
fn is_varint(node: i64) -> bool { return node >= 0 && (nodes[node].kind == N_TPRIM || nodes[node].kind == N_TREF) && nodes[node].op == K_BOOL + 1; }
// The bytes of a `pad` without a number: the next field, a number, is then where it is for C.
fn aligning(gap: i64, after: const i32[:], offset: i64) -> i64 {
    var f: i64 = nodes[gap].next; var i = 0; while f >= 0 && (nodes[f].flags & F_PADDING) != 0 { f = nodes[f].next; i++; } if f < 0 { return 0; }
    let t = after[i]; let c = types[t]; let to = if is_varint(nodes[f].b) { 1 } else if is_link(t) { if c.kept > KEPT_BITS { (c.kept - KEPT_BITS) as i64 } else { c.count } } else if c.class == C_REF || c.class == C_SLICE { 8 } else if c.class == C_PLAIN && t != TY_BOOL { c.size } else { 1 };
    return if to > 1 { (to - offset % to) % to } else { 0 };
}
recursive fn lay_out(t: i32, first: i64, start: i64) {
    let from = work.len; var f = first;
    while f >= 0 { let ft = if nodes[f].b >= 0 { type_of(nodes[f].b) } else { TY_VOID }; work.push(ft); f = nodes[f].next; }
    let base = fields.len as i32; let base_leaf = leaves.len as i32; var offset = start; var flat = true; var owner = false; var root = types[t].def >= 0 && globals[types[t].def].root; var links = false; var plain = true; var i = 0; f = first; var linear: i32 = 0; var keeps = false;
    while f >= 0 {
        let ft = work[from + i]; i++;
        var whole = ft; while types[whole].class >= C_FIXED && types[whole].class <= C_LIMITED { whole = types[whole].a; } for o in opening { if o == whole || same_enum(o, whole) { node_error(f, "aggregate contains itself by value"); stop_here(); } }
        if (nodes[f].flags & F_PADDING) != 0 { offset += if (nodes[f].flags & F_EARLY) != 0 { aligning(f, work[from + i..], offset - start) } else { nodes[f].value }; types[t].padded = true; flat = false; f = nodes[f].next; continue; }
        if !types[ft].flat { flat = false; } if types[ft].owner { owner = true; } if types[ft].root { root = true; } if has_links(ft) || is_link(ft) { links = true; } if nodes[f].a >= 0 || !types[ft].plain_default { plain = false; }
        if linear_used {
            if (nodes[f].b >= 0 && (nodes[nodes[f].b].flags & F_LINEAR) != 0 || types[ft].linear) && types[ft].class != C_SLICE && !types[ft].optional { node_error(f, "a linear field has to be empty after `take`, so it is an optional reference or a slice"); }
            if (types[ft].linear || types[ft].holds > 0 || gathers(ft)) && types[t].class == C_STRUCT && types[t].count > 0 { node_error(f, "a variant of an enum can't hold linear values"); } if gathers(ft) { keeps = true; if is_array(ft) && !globals[types[t].def].root { node_error(f, "an array of what holds linear values can only be in a `root struct`, or be a variable"); } }
        }
        let own: i32 = if types[ft].linear { 1 } else { types[ft].holds }; linear += own;
        fields.push(Field { fixed: if (nodes[f].flags & F_VAR) != 0 || is_varint(nodes[f].b) { if is_link(ft) { 3 } else { 1 } } else if (nodes[f].flags & F_CONST) != 0 || nodes[f].b >= 0 && is_const_type(nodes[f].b) { 2 } else { 0 }, name: nodes[f].name, type_id: ft, offset: offset, leaf: leaves.len as i32 - base_leaf, init: nodes[f].a, alias: all.alias_count, linear: if own > 0 { linear - own } else { -1 } });
        if flat {
            for k in 0..types[ft].leaf_count {
                var l = leaves[types[ft].leaves + k]; l.offset += offset as i32;
                if types[ft].class != C_STRUCT { l.alias = all.alias_count + k; }
                leaves.push(l);
            }
        }
        all.alias_count += 2; offset += types[ft].size; f = nodes[f].next;
    }
    work.resize(from);
    if !flat || leaves.len - base_leaf > 40 { flat = false; leaves.resize(base_leaf); }
    types[t].fields = base; types[t].field_count = fields.len as i32 - base; types[t].leaves = base_leaf; types[t].leaf_count = leaves.len as i32 - base_leaf;
    if linear > 0 && owner { error_at(globals[types[t].def].at, "what holds linear values has a fixed size, so keep arrays that grow in a struct of their own"); }
    types[t].flat = flat; types[t].owner = owner; types[t].root = root; types[t].links = links; types[t].plain_default = plain; types[t].size = offset; types[t].holds = linear; types[t].keeps = keeps;
}
// An enum without fields is a plain number. Others are held in memory: the
// number, then the fields of the variant.
fn count_nodes(first: i64) -> i64 { var n = 0; var v = first; while v >= 0 { n++; v = nodes[v].next; } return n; }
fn tag_type(t: i32) -> i32 { return if types[t].class == C_ENUM && types[t].field_count > 256 { TY_U16 } else { TY_U8 }; }
struct Variant { name: i32, tag: i32, payload: i32 }     // payload: a struct type, or -1
var open_variants: Variant[>..] = [];
// A variant can have fields that are other variants of its enum.
// An enum whose variants get their places: where the next arrays can be, and how far the
// variants reach. The arrays of a variant stay where they are, so nothing else uses
// their place. What a variant names is laid out first, as it can hold that.
struct Placing { of: i32, start: i64, size: i64 }
var layouts: Placing[>..] = [];
recursive fn payload_type(t: i32, tag: i32, first: i64) -> i32 {
    let id = find_type(Type { class: C_STRUCT, count: tag + 1, def: types[t].def, arguments: types[t].arguments }); if id >= 0 { return id; }
    let p = -1 - id; var k = layouts.len - 1; while layouts[k].of != t { k--; } let start = layouts[k].start;
    opening.push(p); lay_out(p, first, start); var e = layouts[k]; if types[p].owner && e.size > e.start { lay_out(p, first, e.size); } else if e.start != start { lay_out(p, first, e.start); } opening.pop(); unlock();
    if types[p].owner { e.start = types[p].size; } e.size = max(e.size, types[p].size); layouts[k] = e; return p;
}
fn early_payload(t: i32, name: i32) -> i32 {
    if types[t].class != C_ENUM || types[t].field_count > 0 { return -1; } var v: i64 = globals[types[t].def].first; var tag: i32 = 0;
    while v >= 0 && nodes[v].name != name { v = nodes[v].next; tag++; } if v < 0 || nodes[v].b < 0 { return -1; } var open = false; for l in layouts { if l.of == t { open = true; } } if !open { return -1; }
    return payload_type(t, tag, nodes[v].b);
}
recursive fn lay_out_enum(t: i32, first: i64) {
    var v = first; var count: i32 = 0; var plain = true; let from = open_variants.len; let kind = if count_nodes(first) > 256 { TY_U16 } else { TY_U8 }; var owner = false; var links = false; layouts.push(Placing { t, types[kind].size, types[kind].size });
    while v >= 0 {
        var one = Variant { name: nodes[v].name, tag: count, payload: -1 };
        if nodes[v].b >= 0 { plain = false; one.payload = payload_type(t, count, nodes[v].b); if types[one.payload].owner { owner = true; } if has_links(one.payload) { links = true; } }
        open_variants.push(one); count++; v = nodes[v].next;
    }
    let size = layouts.pop().size;
    types[t].fields = variants.len as i32; types[t].field_count = count; variants.append(open_variants[from..]); open_variants.resize(from);
    types[t].owner = owner; types[t].links = links; if owner || count > 0 && variants[types[t].fields].payload >= 0 && !types[variants[types[t].fields].payload].plain_default { types[t].plain_default = false; }
    types[t].size = size; types[t].flat = plain; types[t].leaves = leaves.len as i32; types[t].leaf_count = 0;
    if plain { leaves.push(Leaf { kind, 0, all.alias_count }); types[t].leaf_count = 1; all.alias_count++; }
}
fn find_field(t: i32, name: i32) -> i64 {
    for i in types[t].fields..types[t].fields + types[t].field_count { if fields[i].name == name { return i; } }
    return -1;
}
// Whether a value of type t leads to others of type `to`.
fn leads_to(t: i32, to: i32) -> bool {
    var seen: i32[>..] = [t]; var at = 0;
    while at < seen.len {
        let y = types[seen[at]]; at++; let next = seen.len;
        if y.class == C_STRUCT { for f in y.fields..y.fields + y.field_count { seen.push(fields[f].type_id); } }
        else if y.class == C_ENUM { for i in y.fields..y.fields + y.field_count { if variants[i].payload >= 0 { seen.push(variants[i].payload); } } }
        else if y.a >= 0 { seen.push(y.a); }
        var k = next; for i in next..seen.len { let one = seen[i]; if one == to { return true; } var known = one < TY_FIRST; for j in 0..k { if seen[j] == one { known = true; } } if !known { seen[k] = one; k++; } } seen.resize(k);
    }
    return false;
}
// The fields of a variant alone.
fn variant_type(t: i32, v: i64) -> i32 {
    if variants[v].payload >= 0 { return variants[v].payload; }
    let id = find_type(Type { class: C_STRUCT, count: variants[v].tag + 1, def: types[t].def, arguments: types[t].arguments, size: 1 }); if id >= 0 { return id; } unlock(); return -1 - id;
}
inline fn is_link(t: i32) -> bool { return types[t].class == C_REF && types[t].count > 0; }
fn find_variant(t: i32, name: i32) -> i64 {
    for i in types[t].fields..types[t].fields + types[t].field_count { if variants[i].name == name { return i; } }
    return -1;
}

// The type of a leaf as Wasm knows it.
let W32: u8 = 0x7f;
let W64: u8 = 0x7e;
let WF32: u8 = 0x7d;
let WF64: u8 = 0x7c;
recursive fn machine(t: i32) -> u8 {
    if t >= TY_FIRST { return if types[t].class == C_ENUM { W32 } else if types[t].class == C_PLAIN { machine(types[t].base) } else { W64 }; }
    if t == TY_I64 || t == TY_U64 || t == TY_VARINT || t >= TY_NULL { return W64; }
    if t == TY_F32 { return WF32; } if t == TY_F64 { return WF64; }
    return W32;
}
fn index_text(index: i32, out: u8[>..]&) {
    let path = (index - 2) / 2; out.append(if (index & 1) != 0 { " upto " } else { " in " }); out.append(name_text(globals[type_lists[path + 1]].name)); for i in 1..type_lists[path] { out.append("."); out.append(name_text(type_lists[path + 1 + i])); }
}
recursive fn type_text(t: i32, out: u8[>..]&) {
    if t < 0 { out.append("unknown"); return; } if types[t].index > 0 { type_text(types[t].base, out); index_text(types[t].index, out); return; }
    let y = types[t]; if y.linear { out.append("linear "); }
    if y.class == C_NUMBER { out.format(y.count); return; }
    if t < TY_FIRST {
        if t == TY_VOID { out.append("nothing"); } else if t <= TY_F64 { out.append(name_text(K_BOOL as i64 - 128 + t - 1)); } else if t == TY_NULL { out.append("null"); } else { out.append("[]"); }
        return;
    }
    if y.class == C_STRUCT || y.class == C_ENUM { out.append(name_text(globals[y.def].name)); if y.arguments >= 0 { for i in 0..type_lists[y.arguments] { out.append(if i == 0 { "<" } else { ", " }); type_text(type_lists[y.arguments + 1 + i], out); } out.push('>'); } if y.class == C_STRUCT && y.count > 0 { out.append(" (variant)"); } return; }
    if y.fixed { out.append("const "); } type_text(y.a, out);
    if y.class == C_REF { out.append(if y.optional { "?" } else { "&" }); } else if y.class == C_SLICE { out.append("[:]"); } else if y.class == C_GROW { out.append(if y.count == 0 { "[>..]" } else if y.count < 0 { "[..]" } else if y.count < 256 { "[u8]" } else { "[u16]" }); }
    else { out.append("["); if y.class == C_LIMITED { out.append(".."); } out.format(y.count); out.append("]"); }
}
