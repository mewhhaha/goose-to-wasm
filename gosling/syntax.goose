// The syntax tree and its parser. Top-level declarations are read once. The
// body of a function is only skipped, unless it is short or generic, and is
// read again when the function is compiled.
import lexer;
import os;

let N_INT: u8 = 0;       // value; F_WIDE: only a u64 holds it
let N_FLOAT: u8 = 1;     // value: the bits
let N_STRING: u8 = 2;    // value: start in `strings`, b: length
let N_BOOL: u8 = 3;
let N_NULL: u8 = 4;
let N_NAME: u8 = 5;      // name; a: type arguments
let N_UNARY: u8 = 6;     // op a
let N_BINARY: u8 = 7;    // a op b
let N_CALL: u8 = 8;      // a: callee, b: arguments, c: block
let N_MEMBER: u8 = 9;    // a.name; b: type arguments
let N_INDEX: u8 = 10;    // a[b]
let N_SLICE: u8 = 11;    // a[b..c]; F_FROM_END, F_TO_END: ^ before b, c
let N_CAST: u8 = 12;     // a as b; F_BANG
let N_ARRAY: u8 = 13;    // b: elements; c: how often; a: capacity
let N_RECORD: u8 = 14;   // a: type, b: N_FIELD list; F_REST: ends in ..
let N_FIELD: u8 = 15;    // name: a
let N_IF: u8 = 16;       // if a b else c; op 1: guard
let N_BLOCK: u8 = 17;    // b: statements; F_TAIL: the last one is the value; F_EARLY: `block`
let N_WHILE: u8 = 18;    // while a b; value: events
let N_LOOP: u8 = 19;     // loop b; value: events
let N_FOR: u8 = 20;      // for name, second in a..c b; F_REF; d: type of name, op: 1 if c is that of second
let N_MATCH: u8 = 21;    // match a { b }
let N_ARM: u8 = 22;      // a: patterns, b: body, name: payload; F_REF; no patterns: _
let N_RANGE: u8 = 23;    // a..b in a pattern
let N_RETURN: u8 = 24;   // return b from name
let N_BREAK: u8 = 25;    // break a
let N_CONTINUE: u8 = 26;
let N_VAR: u8 = 27;      // name, or b: names; c: type, a: value; F_VAR, F_REF (.=)
let N_ASSIGN: u8 = 28;   // a op= b
let N_MULTI: u8 = 29;    // targets b = a
let N_DEFER: u8 = 30;    // b
let N_LAMBDA: u8 = 31;   // b: N_PARAM list, a: body; value: events; op 1: a local function, 2: that calls itself, c: results; name..d: its nodes
let N_PARAM: u8 = 32;    // name: a = b; F_VAR
let N_CONSTIF: u8 = 33;  // like N_IF
let N_LOCALFN: u8 = 34;  // value: function
let N_CONSTFOR: u8 = 35; // name, second (d) in a; op: 0 values, 1 fields, 2 variants, 3 types; b
let N_CHECK: u8 = 36;    // const assert a; value, b: its message
let N_YIELD: u8 = 37;    // yield a as b: names of variants; F_REF: one without ()
// Types.
let N_TPRIM: u8 = 40;    // op: keyword, a: the array whose index it is; F_VAR: upto
let N_TNAME: u8 = 41;    // name<b>; a: the enum of a variant
let N_TARRAY: u8 = 42;   // a[...]; op: mode, b: size
let N_TREF: u8 = 43;     // a&, a?; op: the type of the distance it is kept as, c: names of the pool it is in
let N_TFN: u8 = 44;

let A_FIXED: u8 = 0;     // T[4]
let A_VAR: u8 = 1;       // T[]
let A_LIMITED: u8 = 2;   // T[..4]
let A_GROW: u8 = 3;      // T[>..]
let A_STACK: u8 = 4;     // T[>..<]
let A_SLICE: u8 = 5;     // T[:]

let F_VAR: u16 = 1;
let F_CONST: u16 = 2;
let F_REF: u16 = 4;
let F_OPTIONAL: u16 = 8;
let F_BANG: u16 = 16;
let F_REST: u16 = 16;
let F_WIDE: u16 = 16;
let F_TAIL: u16 = 32;
let F_PAST: u16 = 128;         // a block whose end is never reached
let F_EARLY: u16 = 64;
let F_FROM_END: u16 = 128;
let F_TO_END: u16 = 256;
let F_PADDING: u16 = 512;
let F_FUNCTIONS: u16 = 1024;   // a block with functions of its own
let F_POOL: u16 = 2048;        // `reusable`
let F_LINEAR: u16 = 4096;      // a type

struct Node {
    kind: u8, op: u8 = 0, flags: u16 = 0, line: i32 = 0,
    a: i32 = -1, b: i32 = -1, c: i32 = -1, d: i32 = -1,
    next: i32 = -1, name: i32 = -1, at: i32 = 0, value: i64 = 0,
}
var nodes: Node[>..] = [];

// Places in a body that can change a local variable, in the order of the text:
// an assignment, `&name`, a name passed to a call, and calls, since a block
// can assign too. A loop knows its range of them, so its start can forget what
// was known. An argument says which one it is of which function.
// `part`: only something in it, or what it leads to.
struct Event { name: i32, callee: i32 = -1, position: i32 = 0, part: bool = false, chosen: bool = false, counts: bool = false }    // chosen: one of several by `if` or `match`; counts: gets a small number, or that much more
var events: Event[>..] = [];
let E_ASSIGN: i32 = -1;            // position: 0 for the variable itself, the name of a field + 1, or -1
let E_ADDRESS: i32 = -2;
let E_CALL: i32 = -3;
let FIELD_AT: i64 = 1000;        // positions from here on are fields of a record
let FIELD_NAMED: i64 = 100000;

let FN_INLINE: i32 = 1;
let FN_EXTERN: i32 = 2;
let FN_EXPORT: i32 = 4;
let FN_RECURSIVE: i32 = 8;
let FN_LIBRARY: i32 = 16;
let FN_GENERIC: i32 = 32;     // has type parameters or parameters without a type
let FN_BLOCKS: i32 = 64;      // is used with blocks, so it is always expanded
let FN_PARSED: i32 = 128;
let FN_LEAVES: i32 = 512;    // has `return from` another function
let FN_VALUE: i32 = 256;      // returns a value without saying so
let FN_LATE: i32 = 1024;      // made by the compiler, after all others
let FN_DEPRECATED: i32 = 4096;
let FN_CORO: i32 = 16384;        // a coroutine: its name and parameters
let FN_RESUME: i32 = 32768;      // what runs it on to its next `yield`
let FN_TRUSTED: i32 = 65536;      // linear values can start and end in it
let FN_CHECKFREE: i32 = 131072;     // no index is checked in it
let FN_ONE_THREAD: i32 = 262144;   // its package only works in the main thread
let FN_PRINTER: i32 = 2048;   // prints a value of its second parameter's type
struct Fn {
    name: i32, space: i32, flags: i32, line: i32,
    params: i32 = -1, param_count: i32 = 0, required: i32 = 0, results: i32 = -1, generics: i32 = -1,
    body: i32 = -1, body_at: i32 = 0, body_len: i32 = 0, body_line: i32 = 0,
    first_event: i32 = 0, last_event: i32 = 0,
    next: i32 = -1, symbol: i32 = -1, signature: i32 = -1, memory_params: i32 = -1, changed_params: i32 = -1,
    block_param: i32 = -1,           // which type parameter stands for a block or function
    loose_param: i32 = -1,           // from which one on no parameter mentions them
    closure: i32 = -1,               // of a block that is a function: which one
    frame: i32 = -1, yields: i32 = -1, resumes: i32 = -1,     // of a coroutine: the declaration of its frame, and types
}
var hook_writes: bool = false;   // and some can change what they print
var hooked: bool = false;        // the program has functions that print its own types

let G_VAR: u8 = 0;
let G_CONST: u8 = 1;
let G_STRUCT: u8 = 2;
let G_ENUM: u8 = 3;
let G_ALIAS: u8 = 4;
let G_SPACE: u8 = 5;
var inner: Fn = Fn { name: 0, space: 0, flags: 0, line: 0 };      // the function inside another that was just read
// The text of a function as this process has read it.
struct Body { node: i32 = -1, first_event: i32 = 0, last_event: i32 = 0 }
var bodies: Body[>..] = [];
struct Global {
    kind: u8, state: u8 = 0, root: bool = false, flags: u16 = 0, name: i32, space: i32, line: i32, at: i32 = 0,
    type_node: i32 = -1, value: i32 = -1,    // of a variable
    first: i32 = -1, generics: i32 = -1,     // fields or variants
    resolved: i32 = -1, address: i64 = 0, number: i64 = 0,    // once resolved
    constant: i32 = -1, user: i32 = -1,      // user: the function that was last seen to use it
    pool: u8 = 0,                            // 1: `reusable`, 2: `reusable[]`
    acts: bool = false,                      // its first value calls something
    fixed: bool = false,                     // the module's memory holds its only value from the start
    coro: i32 = -1,                          // of the frame of a coroutine: the function that runs it
    varies: u8 = 0,                          // whether its values have different sizes in the language's bytes: 1: no, 2: yes
    moves: bool = false,                     // a `let` that something may change through a reference
    known: u8 = 0, told: i32 = -1,           // found once: 1: a constant by its text, 2: one without a type; the type its text tells
    size: i64 = 0, size_type: i32 = -1, size_flex: bool = false,    // as a size
}
var threaded: bool = false;                  // whether the program can start threads

// `import a.b;` is a/b.goose. how 1: `import .a;`, next to the file; 2: with
// the folder of a package, whose name is what comes before the first dot.
struct Import { start: i64, len: i64, from: i64, to: i64 = -1, how: i32 = 0, folder: i64 = 0, folder_len: i64 = 0, at: i64 = 0, line: i32 = 0 }
var imports: Import[>..] = [];

var space: i32 = -1;            // the namespace of the text being read
var no_record: bool = false;    // `x {` does not start a record: the head of a loop or if
var at_statement: bool = false;
var returns_value: bool = false;
var returns_from: bool = false;
// Calls of functions with less text than this become a copy of the body. Only
// the function's own text decides that, so it costs the same wherever it is
// used.
let EXPAND_BELOW: i32 = 60;
// And below which one that takes a block does. Others are made once for each
// block, that then finds the variables around it in memory.
let COPY_BELOW: i32 = 1000;
var ended: bool = false;        // the statement ended with a block

fn add(kind: u8) -> i64 { nodes.push(Node { kind: kind, line: tok.line, at: tok.start as i32 }); return nodes.len - 1; }
// Of the type words, in the order bool, varint, i8, i16, i32, i64, u8, u16, u32, u64.
fn type_bits(kind: u8) -> i64 { let k = kind - K_BOOL; return if k == 2 || k == 6 { 8 } else if k == 3 || k == 7 { 16 } else { 32 }; }
inline fn is(kind: u8) -> bool { return tok.kind == kind; }
inline fn accept(kind: u8) -> bool { if tok.kind != kind { return false; } next_token(); return true; }
fn expect(kind: u8, message: const u8[:]) { if tok.kind != kind { syntax_error(message); return; } next_token(); }
inline fn is_word(word: i64) -> bool { return tok.kind == T_NAME && tok.value == word; }
fn expect_name() -> i32 {
    if tok.kind != T_NAME { syntax_error("expected a name"); return 0; }
    let id = tok.value as i32; next_token(); return id;
}
fn link(first: i32&, last: i32&, node: i64) {
    if first < 0 { first = node as i32; } else { nodes[last].next = node as i32; }
    last = node as i32;
}
fn qualify(outer: i64, name: i64) -> i32 {
    if outer < 0 { return name as i32; }
    var s: u8[>..] = []; s.append(name_text(outer)); s.append("::"); s.append(name_text(name));
    return intern(s) as i32;
}
struct Reading { at: i64, line: i32, token: Token, nodes: i64, events: i64 }
fn mark() -> Reading { return Reading { at: lex_at, line: lex_line, token: tok, nodes: nodes.len, events: events.len }; }
fn rewind(m: Reading) { lex_at = m.at; lex_line = m.line; tok = m.token; nodes.resize(m.nodes); events.resize(m.events); drop_locals(m.nodes); }
// The functions inside the function that is being read.
struct Local { name: i32, lambda: i32 }
var inner_functions: Local[>..] = [];
fn drop_locals(from: i64) { while inner_functions.len > 0 && inner_functions[inner_functions.len - 1].lambda >= from { inner_functions.pop(); } }

// `namespace short = long;` holds in one file.
struct SpaceAlias { source: i32, name: i32, target: i32 }
var space_aliases: SpaceAlias[>..] = [];
var reading: i64 = 0;           // the source being read
fn space_named(name: i32) -> i32 {
    if names[name].alias { for a in space_aliases { if a.name == name && a.source == reading { return a.target; } } } return name;
}
// name or space::name
fn parse_path() -> i32 {
    let outer = accept(T_SCOPE); let name = expect_name();
    if is(T_SCOPE) { next_token(); return qualify(space_named(name), expect_name()); }
    if !outer { return name; }
    var s: u8[>..] = []; s.append("::"); s.append(name_text(name)); let full = intern(s) as i32; names[full].plain = name; return full;
}
// Whether a list of names has the one of its node `id` twice.
fn twice(first: i64, id: i64) -> bool { var p = first; while p >= 0 && p != id { if nodes[p].name == nodes[id].name { return true; } p = nodes[p].next; } return false; }
fn close_angle() {
    if tok.kind == T_SHR { tok.kind = T_GT; return; }
    expect(T_GT, "expected >");
}

var said_linear: bool = false; var linear_used: bool = false;      // in the signature, in the program
var free_used: bool = false; var index_used: bool = false;      // the program has types like `u32 in nodes`
var before_in: bool = false;           // the type of a loop's variable: `in` isn't a part of it
recursive fn parse_type() -> i64 {
    var flags: u16 = 0;
    // `linear` is about the first reference or slice behind it, else about all.
    var linear = is_word(W_LINEAR); if linear { next_token(); said_linear = true; linear_used = true; }
    if accept(K_CONST) { flags = F_CONST; }
    var id: i64 = -1;
    if accept(T_LPAREN) { let outer = before_in; before_in = false; id = parse_type(); before_in = outer; expect(T_RPAREN, "expected )"); }
    else if tok.kind >= K_BOOL && tok.kind <= K_F64 {
        id = add(N_TPRIM); nodes[id].op = tok.kind; next_token();
        if is(K_IN) && !before_in || is_word(W_UPTO) { parse_within(id); if is(T_LBRACK) || is(T_AND) || is(T_QUESTION) { syntax_error("write () around the type of an index"); } }
    } else if accept(K_FN) {
        id = add(N_TFN);
        if accept(T_LPAREN) { while !is(T_RPAREN) && !is(T_EOF) { parse_type(); if !accept(T_COMMA) { break; } } expect(T_RPAREN, "expected )"); }
        // `(a, b)`: several results.
        if accept(T_ARROW) { let m = mark(); var several = accept(T_LPAREN); if several { parse_type(); several = is(T_COMMA); } if several { while accept(T_COMMA) { parse_type(); } expect(T_RPAREN, "expected )"); } else { rewind(m); parse_type(); } }
    } else {
        id = add(N_TNAME); let name = parse_path(); nodes[id].name = name;
        if accept(T_LT) { let arguments = parse_type_list(); nodes[id].b = arguments; close_angle(); }
    }
    loop {
        if is(T_LBRACK) {
            let array = add(N_TARRAY); next_token(); var mode = A_FIXED;
            if accept(T_COLON) { mode = A_SLICE; nodes[array].flags = flags | (if linear { F_LINEAR } else { 0 }); flags = 0; linear = false; }
            else if is(T_RBRACK) { mode = A_VAR; }
            else if accept(T_GT) { expect(T_DOTDOT, "expected .."); mode = A_GROW; if accept(T_LT) { mode = A_STACK; } }
            else if accept(T_DOTDOT) { mode = A_LIMITED; if is(T_RBRACK) { nodes[array].value = -1; } else { let size = parse_inner(false); nodes[array].b = size; } }
            else if tok.kind >= K_BOOL && tok.kind <= K_F64 { mode = A_VAR; if tok.kind > K_BOOL + 1 && tok.kind < K_BOOL + 6 || tok.kind == K_BOOL || tok.kind > K_BOOL + 9 { syntax_error("the length of an array is a u8, u16, u32, u64 or varint"); } if type_bits(tok.kind) < 32 { nodes[array].value = (1 << type_bits(tok.kind) as i64) - 1; } if tok.kind == K_BOOL + 1 { nodes[array].c = 1; } else if tok.kind == K_BOOL + 9 { nodes[array].c = 2; } next_token(); }
            else { let size = parse_inner(false); nodes[array].b = size; }
            nodes[array].a = id as i32; nodes[array].op = mode;
            expect(T_RBRACK, "expected ]"); id = array;
        } else if is(T_AND) || is(T_QUESTION) {
            if is(T_QUESTION) && nodes[id].kind == N_TREF { if (nodes[id].flags & F_OPTIONAL) != 0 { syntax_error("this can be null already"); break; } nodes[id].flags |= F_OPTIONAL; next_token(); continue; }
            let reference = add(N_TREF); nodes[reference].a = id as i32;
            nodes[reference].flags = flags | (if is(T_QUESTION) { F_OPTIONAL } else { 0 }) | (if linear { F_LINEAR } else { 0 }); flags = 0; linear = false;
            next_token(); id = reference;
            // `T&<u32>` and `T&<u32 in pool>`: kept as a distance.
            if is(T_LT) && nodes[reference].op == 0 && text[lex_at] >= 'a' {
                let m = mark(); next_token();
                if tok.kind > K_BOOL && tok.kind <= K_BOOL + 9 {
                    let width = tok.kind; next_token(); var pool: i32 = -1; var end: i32 = -1;
                    if accept(K_IN) { loop { let part = add(N_NAME); let name = if pool < 0 { parse_path() } else { expect_name() }; nodes[part].name = name; link(pool, end, part); if !accept(T_DOT) { break; } } }
                    close_angle(); nodes[reference].op = width; nodes[reference].c = pool;
                } else { rewind(m); break; }
            }
        } else if is(T_DOTDOT) && nodes[id].kind == N_TNAME { next_token(); nodes[id].c = 3; }
        else if is(T_DOT) && nodes[id].kind == N_TNAME {
            let variant = add(N_TNAME); next_token(); let name = expect_name();
            nodes[variant].name = name; nodes[variant].a = id as i32; id = variant;
        } else { break; }
    }
    nodes[id].flags |= flags; if linear { nodes[id].flags |= F_LINEAR; }
    return id;
}
recursive fn parse_type_list() -> i32 {
    var first: i32 = -1; var last: i32 = -1;
    while !is(T_GT) && !is(T_SHR) && !is(T_EOF) { link(first, last, parse_type()); if !accept(T_COMMA) { break; } }
    return first;
}
// After a name: `<` types `>` counts as type arguments only before ( { or a dot.
recursive fn parse_type_arguments(call_only: bool) -> i32 {
    // Most comparisons end here, without a second reading.
    let c = text[lex_at];
    if c == ' ' || c == '=' || c >= '0' && c <= '9' || c == '-' { return -1; }
    let m = mark(); let outer = tentative; let before = failed;
    tentative = true; failed = false;
    next_token();
    let first = parse_type_list();
    if !failed { close_angle(); }
    let good = first >= 0 && !failed && (is(T_LPAREN) || !call_only && (is(T_LCURLY) && !no_record || is(T_DOT)));
    tentative = outer; failed = before;
    if !good { rewind(m); return -1; }
    return first;
}

fn precedence(kind: u8) -> i64 {
    if kind < T_ANDAND || kind > T_SHR { return 0; }
    if kind >= T_ADD {
        if kind == T_ADD || kind == T_SUB { return 9; }
        if kind <= T_MOD { return 10; }
        if kind == T_AND { return 7; } if kind == T_XOR { return 6; } if kind == T_OR { return 5; }
        return 8;
    }
    if kind == T_ANDAND { return 2; } if kind == T_OROR { return 1; }
    if kind == T_EQ || kind == T_NE || kind == T_SAME || kind == T_NSAME { return 3; }
    return 4;
}
// In the body of a coroutine (1), or in a block in one (2).
var in_coro: i64 = 0;
var no_cast: bool = false;      // `as` says which answers a `yield` takes
recursive fn parse_yield() -> i64 {
    if in_coro == 2 { syntax_error("a block can't yield"); return add(N_NULL); }
    let id = add(N_YIELD); next_token(); let outer = at_statement; at_statement = false;
    if !is(T_SEMI) && !is(T_RPAREN) && !is(T_RCURLY) && !is(T_COMMA) && !is(K_AS) { let was = no_cast; no_cast = true; let value = parse_expression(0); nodes[id].a = value as i32; no_cast = was; ended = false; }
    at_statement = outer;
    if accept(K_AS) {
        if tok.kind >= K_BOOL && tok.kind <= K_F64 { syntax_error("behind what a `yield` gives, `as` names the variants that it takes, so write a cast in ()"); }
        let several = accept(T_LPAREN); var first: i32 = -1; var last: i32 = -1; if !several { nodes[id].flags = F_REF; }
        loop { let one = add(N_NAME); var name = parse_path(); while accept(T_DOT) { name = expect_name(); } nodes[one].name = name; link(first, last, one); if !several || !accept(T_COMMA) { break; } }
        if several { expect(T_RPAREN, "expected )"); } nodes[id].b = first;
    }
    return id;
}
// An expression inside another construct.
recursive fn parse_inner(restricted: bool) -> i32 {
    let a = no_record; let b = at_statement; let c = ended; let d = no_cast;
    no_record = restricted; at_statement = false; ended = false; no_cast = false;
    let id = parse_expression(0);
    no_record = a; at_statement = b; ended = c; no_cast = d;
    return id as i32;
}
recursive fn parse_expression(minimum: i64) -> i64 {
    if minimum == 0 && in_coro > 0 && is_word(W_YIELD) { return parse_yield(); }
    if minimum == 0 && (is(T_LCURLY) || tok.kind >= K_IF && tok.kind <= K_CONTINUE) { return parse_control(); }
    var left: i64 = -1;
    if is(T_SUB) || is(T_NOT) || is(T_INV) || is(T_AND) {
        left = add(N_UNARY); let op = tok.kind; next_token();
        let outer = at_statement; at_statement = false;
        let operand = parse_expression(20);
        at_statement = outer;
        nodes[left].op = op; nodes[left].a = operand as i32;
        if op == T_AND { note(operand, E_ADDRESS, 0); }
    } else { left = parse_postfix(parse_primary()); }
    loop {
        if ended { return left; }
        if is(K_AS) { if no_cast { return left; } left = parse_cast(left); continue; }
        let p = precedence(tok.kind);
        if p == 0 || p < minimum { return left; }
        let same_place = tok.kind == T_SAME || tok.kind == T_NSAME; if same_place { note(left, E_ADDRESS, 0); }
        let id = add(N_BINARY); nodes[id].op = tok.kind; next_token();
        let outer = at_statement; at_statement = false;
        let right = parse_expression(p + 1);
        at_statement = outer; ended = false;
        nodes[id].a = left as i32; nodes[id].b = right as i32; left = id;
    }
}
// `u32 in nodes` is a number below the length of an array, `upto` can be that too.
fn parse_within(type_node: i64) {
    index_used = true;
    if is_word(W_UPTO) { nodes[type_node].flags = F_VAR; } next_token(); var path = add(N_NAME); let name = parse_path(); nodes[path].name = name;
    while accept(T_DOT) { let part = add(N_MEMBER); nodes[part].a = path as i32; let field = expect_name(); nodes[part].name = field; path = part; } nodes[type_node].a = path as i32;
}
// `as u8[8]&` and `as u8&;` go on with their type, `as u8 & 1` is a number.
fn goes_on() -> bool {
    var i = lex_at; while text[i] == ' ' { i++; } if text[i] == '[' { return true; } if text[i] != '&' { return false; }
    i++; while text[i] == ' ' { i++; } return text[i] == ';' || text[i] == ')' || text[i] == ',' || text[i] == ']' || text[i] == '}' || text[i] == '?';
}
recursive fn parse_cast(value: i64) -> i64 {
    let id = add(N_CAST); next_token();
    if accept(T_NOT) { nodes[id].flags = F_BANG; }
    let type_node = add(N_TPRIM);
    if tok.kind >= K_BOOL && tok.kind <= K_F64 && !goes_on() {
        nodes[type_node].op = tok.kind; next_token(); nodes[id].b = type_node as i32;
        if is(K_IN) || is_word(W_UPTO) { parse_within(type_node); }
    }
    else { let written = parse_type(); nodes[id].b = written as i32; }
    nodes[id].a = value as i32;
    return id;
}
// Records that a local variable may change here: the first name of a path.
fn note(node: i64, what: i32, position: i64) { note_in(node, what, position, false); }
recursive fn note_in(node: i64, what: i32, position: i64, chosen: bool) {
    var id = node; if id < 0 { return; }
    if nodes[id].kind == N_IF { note_in(nodes[id].b, what, position, true); note_in(nodes[id].c, what, position, true); return; }
    if nodes[id].kind == N_MATCH { var arm: i64 = nodes[id].b; while arm >= 0 { if nodes[arm].kind == N_ARM { note_in(nodes[arm].b, what, position, true); } arm = nodes[arm].next; } return; }
    if nodes[id].kind == N_BLOCK && (nodes[id].flags & F_EARLY) != 0 || nodes[id].kind == N_LOOP { var leaves: i64 = nodes[id].c; while leaves >= 0 { note_in(nodes[leaves].a, what, position, true); leaves = nodes[leaves].b; } }
    if nodes[id].kind == N_BLOCK { if (nodes[id].flags & F_TAIL) != 0 { id = nodes[id].b; while nodes[id].next >= 0 { id = nodes[id].next; } note_in(id, what, position, true); } return; }
    let whole = id; while nodes[id].kind == N_MEMBER || nodes[id].kind == N_INDEX || nodes[id].kind == N_SLICE { id = nodes[id].a; }
    if nodes[id].kind != N_NAME { return; }
    events.push(Event { name: nodes[id].name, callee: what, position: position as i32, part: id != whole, chosen: chosen });
}
recursive fn parse_postfix(start: i64) -> i64 {
    var left = start;
    loop {
        if ended { return left; }
        if is(T_LPAREN) { left = parse_call(left); }
        else if is(T_DOT) {
            let id = add(N_MEMBER); next_token();
            let name = expect_name(); nodes[id].name = name; nodes[id].a = left as i32;
            if is(T_LT) { let arguments = parse_type_arguments(true); nodes[id].b = arguments; }
            left = id;
            if is(T_LCURLY) && !no_record && nodes[nodes[id].a].kind == N_NAME {
                nodes[id].kind = N_TNAME; nodes[id].b = -1; nodes[nodes[id].a].kind = N_TNAME; nodes[nodes[id].a].b = nodes[nodes[id].a].a; nodes[nodes[id].a].a = -1;
                left = parse_record(id);
            }
        } else if is(T_LBRACK) {
            var id = add(N_INDEX); next_token(); var low: i32 = -1; var high: i32 = -1; var flags: u16 = 0;
            if !is(T_DOTDOT) { if accept(T_XOR) { flags |= F_FROM_END; } low = parse_inner(false); }
            if accept(T_DOTDOT) {
                nodes[id].kind = N_SLICE;
                if !is(T_RBRACK) { if accept(T_XOR) { flags |= F_TO_END; } high = parse_inner(false); }
            }
            if nodes[id].kind == N_INDEX && flags != 0 { syntax_error("^ bounds are only valid in slices"); }
            nodes[id].a = left as i32; nodes[id].b = low; nodes[id].c = high; nodes[id].flags = flags;
            expect(T_RBRACK, "expected ]"); left = id;
        } else if is(K_AS) && !no_cast { left = parse_cast(left); }
        else { return left; }
    }
}
recursive fn parse_call(callee: i64) -> i64 {
    let id = add(N_CALL); nodes[id].line = nodes[callee].line; next_token();
    nodes[id].a = callee as i32;
    var first: i32 = -1; var last: i32 = -1; var position = 0; var name: i32 = nodes[callee].name;
    if nodes[callee].kind == N_MEMBER { note(nodes[callee].a, name, 0); position = 1; }
    while !is(T_RPAREN) && !is(T_EOF) {
        let argument = parse_inner(false); link(first, last, argument);
        note(argument, name, position); position++;
        if !accept(T_COMMA) { break; }
    }
    nodes[id].b = first;
    if !is(T_RPAREN) { also(SAY_NOTE, "opening delimiter", nodes[id].at); syntax_error("expected ) after call arguments"); return id; }
    next_token();
    if is(T_LCURLY) && !no_record { let lambda = parse_lambda(); nodes[id].c = lambda as i32; if at_statement { ended = true; } }
    if name == W_EMBED_FILE && first >= 0 && nodes[first].kind == N_STRING { embed(id, first); return id; }
    if name == W_EMBED_SHADER && first >= 0 && nodes[first].kind == N_STRING { embed_shader_text(id, first); return id; }
    if nodes[callee].kind == N_NAME { events.push(Event { name: name, callee: E_CALL }); }
    return id;
}
// embed_file("name") is the text of that file.
struct Embedded { start: i64, end: i64, path_end: i64 }
// What is written in the end, by this program or with what it makes, and the
// names of these files in the errors. Nothing that is read may be lost by that.
struct Output { path: i64, path_end: i64, what: const u8[:] }
var outputs: Output[>..] = [];
// A path without `.`, `..` and doubled slashes, as far as that can be said without looking.
fn plain_path(path: const u8[:], to: u8[>..]&) {
    let rooted = path.len > 0 && (path[0] == '/' || path[0] == '\\'); if rooted { to.push('/'); } let root = to.len; var at = 0; var fixed = root;
    while at < path.len {
        let start = at; while at < path.len && path[at] != '/' && path[at] != '\\' { at++; } let part = path[start..at]; at++;
        if part.len == 0 || same(part, ".") { continue; }
        if same(part, "..") { if to.len > fixed { to.pop(); while to.len > fixed && to[to.len - 1] != '/' { to.pop(); } continue; } if rooted { continue; } }
        to.append(part); to.push('/'); if same(part, "..") { fixed = to.len; }
    }
}
fn replaces(path: const u8[:]) -> i64 { if outputs.len == 0 { return -1; } var own: u8[>..] = []; plain_path(path, own); for o, i in outputs { if same(strings[o.path..o.path_end], own) { return i; } } return -1; }
fn stop_replacing(what: const u8[:], others: const u8[:]) { write_stderr("goosew: "); write_stderr(what); write_stderr(" would overwrite a source file"); write_stderr(others); write_stderr("\n"); exit(1); }
fn see_output(path: const u8[:], what: const u8[:]) { if path.len == 0 { return; } if replaces(path) >= 0 { stop_replacing(what, if outputs.len == 1 && same(what, "runtime output") { " or the output" } else { " or another output" }); } let at = strings.len; plain_path(path, strings); outputs.push(Output { at, strings.len, what }); }
fn keep_input(path: const u8[:]) { let i = replaces(path); if i >= 0 { if jobs > 1 { exit(AGAIN_ALONE); } stop_replacing(outputs[i].what, if i == 0 { "" } else if same(outputs[i].what, "runtime output") { " or the output" } else { " or another output" }); } }
var embedded: Embedded[>..] = [];      // for the list of files. The path follows the text
fn embed(node: i64, argument: i64) {
    let s = sources[source_of(nodes[node].at)]; var path: u8[>..] = []; var folder = s.path_end; while folder > s.path_start && strings[folder - 1] != '/' { folder--; }
    path.append(strings[s.path_start..folder]); path.append(strings[nodes[argument].value..nodes[argument].value + nodes[argument].b]);
    normal_path(path); keep_input(path); let start = strings.len; if !read_file(path, strings) { looked(path, false, ""); error_at(nodes[node].at, "cannot read this file"); return; }
    nodes[node].kind = N_STRING; nodes[node].value = start; nodes[node].b = (strings.len - start) as i32;
    for e in embedded { if same(strings[e.end..e.path_end], path) { return; } } embedded.push(Embedded { start, strings.len, strings.len + path.len }); strings.append(path);
}
// embed_shader("name.vert"), or with the stage and then its parts, is a shader
// with its stage in front.
fn embed_shader_text(node: i64, first: i64) {
    var whole: u8[>..] = []; whole.append("GWEB\0"); var part: i64 = nodes[first].next;
    let stage = nodes[first].value; var count: i64 = nodes[first].b;
    if part < 0 {
        embed(node, first); var at = stage + count; while at > stage && strings[at - 1] != '.' && strings[at - 1] != '/' { at--; }
        whole.append(strings[at..stage + count]); whole.push(0); if nodes[node].kind == N_STRING { whole.append(strings[nodes[node].value..nodes[node].value + nodes[node].b]); }
    } else { whole.append(strings[stage..stage + count]); whole.push(0); }
    while part >= 0 {
        if nodes[part].kind != N_STRING { error_at(nodes[node].at, "the parts of a shader have to be texts"); return; }
        whole.append(strings[nodes[part].value..nodes[part].value + nodes[part].b]); part = nodes[part].next; if part >= 0 { whole.push('\n'); }
    }
    nodes[node].kind = N_STRING; nodes[node].value = strings.len; nodes[node].b = whole.len as i32; strings.append(whole);
}
recursive fn parse_lambda() -> i64 {
    let id = add(N_LAMBDA); let first_event = events.len; next_token();
    var params: i32 = -1;
    if is(T_NAME) || is(K_VAR) {
        let m = mark(); let outer = tentative; let before = failed; tentative = true; failed = false;
        params = parse_params(T_FATARROW);
        let good = !failed && is(T_FATARROW);
        tentative = outer; failed = before;
        if good { next_token(); nodes[id].flags = F_VAR; } else { rewind(m); params = -1; }
    }
    let outer = in_coro; if in_coro > 0 { in_coro = 2; } let body = parse_block_rest(); in_coro = outer;
    nodes[id].a = body as i32; nodes[id].b = params; nodes[id].value = first_event << 32 | events.len; nodes[id].name = id as i32; nodes[id].d = nodes.len as i32;
    return id;
}
recursive fn parse_params(closing: u8) -> i32 {
    var first: i32 = -1; var last: i32 = -1; var defaults = false;
    while !is(closing) && !is(T_EOF) {
        let mutable = accept(K_VAR);
        let id = add(N_PARAM); let name = expect_name(); nodes[id].name = name;
        if mutable { nodes[id].flags = F_VAR; }
        if accept(T_COLON) { let written = parse_type(); nodes[id].a = written as i32; }
        if closing == T_RPAREN && accept(T_ASSIGN) { if nodes[id].a < 0 { syntax_error("a parameter with a default needs a type"); } let value = parse_inner(false); nodes[id].b = value; defaults = true; }
        else if defaults { syntax_error("parameters with a default come last"); }
        link(first, last, id); if twice(first, id) { var p = first; while nodes[p].name != name { p = nodes[p].next; } also(SAY_NOTE, "previously declared", nodes[p].at); tok.start = nodes[id].at; syntax_error(str("duplicate declaration name: `", name_text(name), "`")); }
        if !accept(T_COMMA) { break; }
    }
    return first;
}
recursive fn parse_record(type_node: i64) -> i64 {
    let id = add(N_RECORD); next_token(); var index = 0; var named = 0;
    var first: i32 = -1; var last: i32 = -1;
    while !is(T_RCURLY) && !is(T_EOF) {
        if accept(T_DOTDOT) { nodes[id].flags |= F_REST; break; }
        if is(K_CONST) { link(first, last, parse_const(2)); nodes[id].flags |= F_CONST; accept(T_COMMA); continue; }
        let field = add(N_FIELD);
        if is(T_NAME) && next_is_colon() { let name = expect_name(); nodes[field].name = name; next_token(); }
        if nodes[field].name >= 0 { named++; } if named != 0 && named <= index { syntax_error("either all fields have names here, or none"); }
        let value = parse_inner(false); nodes[field].a = value;
        // A field that is a reference needs the place of its value.
        if nodes[type_node].a < 0 { note(value, nodes[type_node].name, if nodes[field].name >= 0 { FIELD_NAMED + nodes[field].name } else { FIELD_AT + index }); } index++;
        link(first, last, field);
        if !accept(T_COMMA) { break; }
    }
    expect(T_RCURLY, "expected }");
    nodes[id].a = type_node as i32; nodes[id].b = first;
    return id;
}
// `from` is only a word of the language when a name follows it.
fn from_target() -> bool { var at = lex_at; while text[at] == ' ' { at++; } return class_of(text[at]) == 1 && lex_at != at; }
fn next_is_colon() -> bool {
    var at = lex_at;
    while text[at] == ' ' || text[at] == '\n' || text[at] == '\r' || text[at] == '\t' { at++; }
    return text[at] == ':' && text[at + 1] != ':';
}
recursive fn parse_primary() -> i64 {
    let kind = tok.kind;
    if kind == T_NAME || kind == T_SCOPE {
        if in_coro > 0 && is_word(W_YIELD) { syntax_error("inside another expression a `yield` needs () around it"); }
        let id = add(N_NAME); let name = parse_path(); nodes[id].name = name;
        if name >= W_HAS_DEFAULT && name <= W_HOLDS_LINEAR && is(T_LT) && text[lex_at] != ' ' {
            let m = mark(); let outer = tentative; let before = failed; tentative = true; failed = false; next_token(); let types = parse_type_list(); if !failed { close_angle(); }
            let good = types >= 0 && !failed && !is(T_LPAREN); tentative = outer; failed = before; if good { nodes[id].op = 1; nodes[id].a = types; return id; } rewind(m);
        }
        if is(T_LT) { let arguments = parse_type_arguments(false); nodes[id].a = arguments; }
        if is(T_LCURLY) && !no_record { nodes[id].kind = N_TNAME; nodes[id].b = nodes[id].a; nodes[id].a = -1; return parse_record(id); }
        return id;
    }
    if kind == T_INT || kind == T_FLOAT || kind == T_STRING {
        let id = add(if kind == T_INT { N_INT } else if kind == T_FLOAT { N_FLOAT } else { N_STRING });
        nodes[id].value = tok.value;
        if kind == T_STRING { nodes[id].b = tok.len as i32; } else if tok.len != 0 { nodes[id].flags = F_WIDE; }
        next_token(); return id;
    }
    if kind == K_TRUE || kind == K_FALSE || kind == K_NULL || kind == K_SELF {
        let id = add(if kind == K_NULL { N_NULL } else if kind == K_SELF { N_NAME } else { N_BOOL }); if kind == K_SELF { nodes[id].name = K_SELF as i32 - 128; }
        nodes[id].value = if kind == K_TRUE { 1 } else { 0 };
        next_token(); return id;
    }
    if accept(T_LPAREN) { let id = parse_inner(false); expect(T_RPAREN, "expected )"); return id; }
    if is(T_LBRACK) {
        let id = add(N_ARRAY); next_token();
        if accept(T_DOTDOT) { let capacity = parse_inner(false); nodes[id].a = capacity; }
        else {
            var first: i32 = -1; var last: i32 = -1;
            while !is(T_RBRACK) && !is(T_EOF) {
                link(first, last, parse_inner(false));
                if accept(T_SEMI) { let count = parse_inner(false); nodes[id].c = count; break; }
                if !accept(T_COMMA) { break; }
            }
            nodes[id].b = first;
        }
        expect(T_RBRACK, "expected ]"); return id;
    }
    syntax_error("expected an expression");
    return add(N_NULL);
}
var breaks: i32 = -1;         // those with a value of the innermost loop or block, linked
recursive fn parse_control() -> i64 {
    let kind = tok.kind; let id = add(N_BLOCK);
    if kind == T_LCURLY || kind == K_BLOCK {
        let outer = breaks; if kind == K_BLOCK { next_token(); breaks = -1; }
        let body = parse_block(); if kind == K_BLOCK { nodes[body].flags |= F_EARLY; nodes[body].c = breaks; } breaks = outer;
        if at_statement { ended = true; } return body;
    }
    next_token();
    if kind == K_IF {
        let condition = parse_inner(true); let yes = parse_block(); var no: i64 = -1;
        if accept(K_ELSE) { if is(K_IF) { let outer = at_statement; at_statement = false; no = parse_control(); at_statement = outer; } else { no = parse_block(); } }
        nodes[id].kind = N_IF; nodes[id].a = condition; nodes[id].b = yes as i32; nodes[id].c = no as i32;
    } else if kind == K_WHILE || kind == K_LOOP || kind == K_FOR {
        let first = events.len; nodes[id].kind = if kind == K_WHILE { N_WHILE } else if kind == K_LOOP { N_LOOP } else { N_FOR };
        if kind == K_WHILE { let condition = parse_inner(true); nodes[id].a = condition; }
        if kind == K_FOR {
            if accept(T_AND) { nodes[id].flags = F_REF; }
            let name = expect_name(); nodes[id].name = name;
            before_in = true; if accept(T_COLON) { let written = parse_type(); nodes[id].d = written as i32; }
            nodes[id].op = 0;
            var second: i32 = -1; if accept(T_COMMA) { second = expect_name(); if accept(T_COLON) { let written = parse_type(); nodes[id].c = written as i32; nodes[id].op = 1; } } before_in = false;
            expect(K_IN, "expected in");
            let from = parse_inner(true); nodes[id].a = from;
            if is(T_DOTDOT) && nodes[id].op == 1 { syntax_error("the second name counts the steps of a range, always as an i64"); } if accept(T_DOTDOT) { let to = parse_inner(true); nodes[id].c = to; nodes[id].op = 0; }
            // Both names, so that a range has none: the second one, plus one, above the events.
            nodes[id].at = second;
        }
        let outer = breaks; breaks = -1; let body = parse_block(); nodes[id].b = body as i32;
        nodes[id].value = first << 32 | events.len; if kind == K_LOOP { nodes[id].c = breaks; } breaks = outer;
    } else if kind == K_MATCH {
        nodes[id].kind = N_MATCH; let value = parse_inner(true); nodes[id].a = value;
        expect(T_LCURLY, "expected {"); let arms = parse_arms(); nodes[id].b = arms; var a = arms; while a >= 0 { if nodes[a].kind == N_ARM && (nodes[a].flags & F_REF) != 0 { note(value, E_ADDRESS, 1); break; } a = nodes[a].next; }
    } else if kind == K_RETURN {
        nodes[id].kind = N_RETURN; var first: i32 = -1; var last: i32 = -1; if !is(T_SEMI) { returns_value = true; }
        while !is(T_SEMI) && !is(T_RCURLY) && !is(T_EOF) && !(is_word(W_FROM) && from_target()) { link(first, last, parse_inner(no_record)); if !accept(T_COMMA) { break; } }
        nodes[id].b = first;
        if is_word(W_FROM) { returns_from = true; next_token(); let target = parse_path(); nodes[id].name = target; var inside = false; for f in open_names { if f == target { inside = true; } } if !inside { leaves_far(target, tok.start); } }
        return id;
    } else if kind == K_BREAK {
        nodes[id].kind = N_BREAK;
        if !is(T_SEMI) && !is(T_RCURLY) && !is(T_EOF) { let value = parse_inner(no_record); nodes[id].a = value; nodes[id].b = breaks; breaks = id as i32; }
        return id;
    } else if kind == K_CONTINUE { nodes[id].kind = N_CONTINUE; return id; }
    else { syntax_error("unexpected word"); }
    if at_statement { ended = true; }
    return id;
}
recursive fn parse_arms() -> i32 {
    var first: i32 = -1; var last: i32 = -1;
    while !is(T_RCURLY) && !is(T_EOF) {
        if is(K_CONST) { link(first, last, parse_const(1)); accept(T_COMMA); continue; }
        let arm = add(N_ARM); link(first, last, arm);
        if is_word(W_UNDERSCORE) { next_token(); }
        else {
            var pattern: i32 = -1; var end: i32 = -1;
            loop {
                var item = parse_pattern();
                if accept(T_DOTDOT) { let range = add(N_RANGE); let high = parse_pattern(); nodes[range].a = item as i32; nodes[range].b = high as i32; item = range; }
                link(pattern, end, item);
                if is(T_AND) || is(T_NAME) { if pattern != end { syntax_error("a list of patterns can't have a name for the fields"); } if accept(T_AND) { nodes[arm].flags = F_REF; } let name = expect_name(); nodes[arm].name = name; break; }
                if !accept(T_COMMA) { break; }
            }
            nodes[arm].a = pattern;
        }
        expect(T_FATARROW, "expected =>");
        let body = parse_inner(false); nodes[arm].b = body;
        if !accept(T_COMMA) { break; }
    }
    expect(T_RCURLY, "expected }");
    return first;
}
recursive fn parse_pattern() -> i64 {
    if is(T_SUB) { let id = add(N_UNARY); next_token(); if is(T_INT) && tok.len != 0 && tok.value as! u64 != 9223372036854775808 { syntax_error("this number is too small"); } nodes[id].op = T_SUB; let value = parse_primary(); nodes[id].a = value as i32; return id; }
    if is(T_INT) { return parse_primary(); }
    let id = add(N_NAME); let name = parse_path(); nodes[id].name = name; return id;
}
recursive fn parse_block() -> i64 { expect(T_LCURLY, "expected {"); return parse_block_rest(); }
recursive fn parse_block_rest() -> i64 {
    let id = add(N_BLOCK);
    let a = no_record; let b = at_statement; let c = ended;
    no_record = false; at_statement = false; ended = false;
    var first: i32 = -1; var last: i32 = -1; var reached: i32 = -2;     // the breaks before the end of what is reached
    while !is(T_RCURLY) && !is(T_EOF) {
        if is(K_GUARD) {
            // The rest of the block is what the condition guards.
            let split = add(N_IF); nodes[split].op = 1; next_token();
            let condition = parse_inner(true); var no: i64 = -1;
            if accept(K_ELSE) { no = parse_block(); accept(T_SEMI); } else { expect(T_SEMI, "expected ;"); }
            let rest = parse_block_rest();
            nodes[split].a = condition; nodes[split].b = rest as i32; nodes[split].c = no as i32;
            nodes[id].flags |= nodes[rest].flags & F_TAIL;
            link(first, last, split); nodes[id].b = first;
            no_record = a; at_statement = b; ended = c; return id;
        }
        let statement = parse_statement(); if nodes[statement].kind == N_LOCALFN { nodes[id].flags |= F_FUNCTIONS; nodes[statement].c = id as i32; }
        link(first, last, statement); if reached == -2 && nodes[statement].kind >= N_RETURN && nodes[statement].kind <= N_CONTINUE { reached = breaks; if !is(T_RCURLY) && !(is(T_SEMI) && text[lex_at] == '}') { nodes[id].flags |= F_PAST; } }
        if nodes[statement].kind < N_VAR || nodes[statement].kind == N_YIELD || nodes[statement].kind == N_CONSTIF || nodes[statement].kind == N_CONSTFOR {
            if is(T_RCURLY) { nodes[id].flags |= F_TAIL; } else if !ended { expect(T_SEMI, "expected ;"); } else if accept(T_SEMI) { }
        }
        ended = false;
    }
    nodes[id].b = first; if reached != -2 { breaks = reached; }
    if !is(T_RCURLY) { var open: i64 = nodes[id].at; while open > 0 && text[open] != '{' { open--; } also(SAY_NOTE, "opening `{`", open); syntax_error("expected } before end of file"); } else { next_token(); }
    no_record = a; at_statement = b; ended = c;
    return id;
}
recursive fn parse_statement() -> i64 {
    if accept(K_REUSABLE) { var kind: u8 = 1; if accept(T_LBRACK) { next_token(); kind = 2; } let id = parse_variable(); nodes[id].flags |= F_POOL; nodes[id].op = kind; expect(T_SEMI, "expected ;"); return id; }
    if is(K_LET) || is(K_VAR) || is(K_CONST) {
        if is(K_CONST) && const_word() != 0 {
            if const_word() == 2 { let id = parse_const_assert(); ended = true; return id; }
            let id = parse_const(0); ended = true; return id;
        }
        let id = parse_variable(); expect(T_SEMI, "expected ;"); return id;
    }
    if is(K_DEFER) {
        let id = add(N_DEFER); next_token(); var body: i64 = -1;
        if is(T_LCURLY) { body = parse_block(); accept(T_SEMI); }
        else if is(K_LET) || is(K_VAR) || is(K_CONST) { syntax_error("`defer` takes a statement or a block"); }
        else { body = add(N_BLOCK); let inner = parse_statement(); if nodes[inner].kind == N_LOCALFN { syntax_error("`defer` takes a statement or a block"); } nodes[body].b = inner as i32; if !accept(T_SEMI) && !ended && nodes[inner].kind < N_VAR { syntax_error("expected ;"); } }
        nodes[id].b = body as i32; return id;
    }
    if is_word(W_CORO) && text[lex_at + 1] == 'f' && text[lex_at + 2] == 'n' { syntax_error("a coroutine can't be inside of a function"); }
    if is(K_FN) || is(K_RECURSIVE) || is(K_SIMD) || is_word(W_DEPRECATED) && (text[lex_at + 1] == '"' || text[lex_at + 1] == 'f' && text[lex_at + 2] == 'n') || is_word(W_INLINE) && text[lex_at + 1] == 'f' && text[lex_at + 2] == 'n' {
        let id = add(N_LOCALFN); parse_function(0); let f = inner; let lambda = add(N_LAMBDA);
        // A block that its own `return` leaves.
        nodes[lambda].a = f.body; nodes[lambda].b = f.params; nodes[lambda].c = f.results; nodes[lambda].op = 1; nodes[lambda].flags = if (f.flags & FN_VALUE) != 0 || f.results < 0 && ends_in_call(f.body) { F_VAR | F_TAIL } else { F_VAR };
        nodes[lambda].value = (f.first_event as i64) << 32 | f.last_event;
        if (f.flags & FN_RECURSIVE) != 0 { nodes[lambda].op = 2; } nodes[lambda].name = id as i32; nodes[lambda].d = nodes.len as i32;
        nodes[id].a = lambda as i32; nodes[id].b = f.generics; nodes[id].name = f.name; inner_functions.push(Local { f.name, lambda as i32 }); return id;
    }
    at_statement = true; ended = false;
    let left = parse_expression(0);
    at_statement = false;
    if ended { return left; }
    if tok.kind >= T_ASSIGN && tok.kind < KW || is(T_BIND) || is(T_INC) || is(T_DEC) {
        let id = add(N_ASSIGN); let op = tok.kind; next_token(); var value: i64 = -1;
        if op == T_INC || op == T_DEC {
            value = add(N_INT); nodes[value].value = 1; nodes[id].op = if op == T_INC { T_ADD } else { T_SUB };
        } else { value = parse_inner(false); nodes[id].op = if op == T_BIND || op == T_ASSIGN { op } else { op - T_SET }; if op == T_BIND { note(value, E_ADDRESS, 0); } }
        nodes[id].a = left as i32; nodes[id].b = value as i32;
        note(left, E_ASSIGN, if nodes[left].kind == N_NAME { 0 } else if nodes[left].kind == N_MEMBER { nodes[left].name + 1 } else { -1 });
        if nodes[left].kind == N_NAME && nodes[value].kind == N_INT && nodes[value].value <= 4096 && (nodes[id].op == T_ASSIGN || nodes[id].op == T_ADD) { events[events.len - 1].counts = true; }
        expect(T_SEMI, "expected ;"); return id;
    }
    if is(T_COMMA) {
        let id = add(N_MULTI); var first: i32 = left as i32; var last: i32 = left as i32; note(left, E_ASSIGN, 0);
        while accept(T_COMMA) { let target = parse_inner(false); note(target, E_ASSIGN, 0); link(first, last, target); }
        expect(T_ASSIGN, "expected ="); let value = parse_inner(false);
        nodes[id].b = first; nodes[id].a = value; expect(T_SEMI, "expected ;"); return id;
    }
    return left;
}
fn next_is_text() -> bool { var at = tok.end; while text[at] == ' ' { at++; } return text[at] == '"'; }
// What follows `const`: 1 `if` or `for`, 2 `assert`.
fn const_word() -> i64 {
    var at = tok.end; while text[at] == ' ' { at++; } var end = at; while class_of(text[end]) == 1 { end++; }
    let word = text[at..end]; while text[end] == ' ' { end++; } if text[end] == '=' || text[end] == ':' || text[end] == ',' || text[end] == '.' && text[end + 1] == '=' { return 0; } return if same(word, "if") || same(word, "for") { 1 } else if same(word, "assert") { 2 } else { 0 };
}
recursive fn parse_const_assert() -> i64 {
    let id = add(N_CHECK); next_token(); next_token(); let c = parse_inner(false); nodes[id].a = c; expect(T_COMMA, "expected , and a message"); if !is(T_STRING) { syntax_error("the message is a text"); return id; }
    nodes[id].value = tok.value; nodes[id].b = tok.len as i32; next_token(); expect(T_SEMI, "expected ;"); return id;
}
struct OuterCheck { node: i64, space: i32 }
var outer_checks: OuterCheck[>..] = [];
// `const if` and `const for` where statements (0), arms of a match (1) or
// fields of a record (2) stand.
recursive fn parse_const(place: i64) -> i64 {
    next_token(); let looping = is(K_FOR); let id = add(if looping { N_CONSTFOR } else { N_CONSTIF }); next_token(); var no: i32 = -1;
    if looping {
        expect(T_LT, "expected <"); let name = expect_name(); nodes[id].name = name; if accept(T_COMMA) { let second = expect_name(); nodes[id].d = second; if accept(T_COMMA) { let third = expect_name(); nodes[id].value = third as i64 + 1; } } close_angle(); expect(K_IN, "expected in");
        var first: i32 = -1; var last: i32 = -1;
        if accept(T_LBRACK) { while !is(T_RBRACK) && !is(T_EOF) { link(first, last, parse_inner(false)); if !accept(T_COMMA) { break; } } expect(T_RBRACK, "expected ]"); }
        else {
            if is_word(W_FIELDS) { nodes[id].op = 1; } else if is_word(W_FIELDS + 1) { nodes[id].op = 2; } else if is_word(W_FIELDS + 2) { nodes[id].op = 3; } else { syntax_error("expected fields, variants, types or a list"); }
            let types_only = is_word(W_FIELDS + 2); next_token(); expect(T_LT, "expected <"); first = parse_type_list(); close_angle(); if first < 0 && !types_only { syntax_error("expected a type"); }
        }
        nodes[id].a = first;
        let two = nodes[id].d >= 0; if (nodes[id].op == 0 || nodes[id].op == 3) == two || two && nodes[id].a >= 0 && nodes[nodes[id].a].next >= 0 { syntax_error("a different number of names is needed here"); } let third = nodes[id].value - 1; if third >= 0 && nodes[id].op != 1 { syntax_error("only `fields` gives a third name, the type of the field"); } if two && (nodes[id].d == nodes[id].name || third == nodes[id].name || third == nodes[id].d) { syntax_error("two names are the same"); }
    } else { let condition = parse_inner(true); nodes[id].a = condition; }
    let yes = parse_const_body(place);
    if !looping && accept(K_ELSE) { no = if is(K_CONST) { parse_const(place) as i32 } else { parse_const_body(place) }; }
    nodes[id].b = yes; nodes[id].c = no; return id;
}
recursive fn parse_const_body(place: i64) -> i32 {
    if place == 0 { return parse_block() as i32; } expect(T_LCURLY, "expected {"); if place == 1 { return parse_arms(); }
    var first: i32 = -1; var last: i32 = -1;
    while !is(T_RCURLY) && !is(T_EOF) {
        if is(K_CONST) { link(first, last, parse_const(2)); accept(T_COMMA); continue; }
        let field = add(N_FIELD); if is(T_NAME) && next_is_colon() { let name = expect_name(); nodes[field].name = name; next_token(); }
        let value = parse_inner(false); nodes[field].a = value; link(first, last, field); if !accept(T_COMMA) { break; }
    }
    expect(T_RCURLY, "expected }"); return first;
}
recursive fn parse_variable() -> i64 {
    let id = add(N_VAR); let kind = tok.kind; next_token();
    let name = expect_name(); nodes[id].name = name;
    if is(T_COMMA) {
        var first: i32 = -1; var last: i32 = -1;
        let one = add(N_NAME); nodes[one].name = name; link(first, last, one);
        while accept(T_COMMA) { let more = add(N_NAME); let other = expect_name(); nodes[more].name = other; link(first, last, more); }
        nodes[id].b = first;
    }
    var flags: u16 = if kind == K_VAR { F_VAR } else if kind == K_CONST { F_CONST } else { 0 };
    if accept(T_COLON) { let written = parse_type(); nodes[id].c = written as i32; }
    if accept(T_BIND) { flags |= F_REF; let value = parse_inner(false); nodes[id].a = value; note(value, E_ADDRESS, 0); }
    else if accept(T_ASSIGN) {
        var first: i32 = -1; var last: i32 = -1;
        loop { link(first, last, parse_inner(false)); if !accept(T_COMMA) { break; } }
        nodes[id].a = first; if first >= 0 && nodes[first].kind == N_LAMBDA { inner_functions.push(Local { name, first }); }
    }
    nodes[id].flags = flags; if nodes[id].a < 0 && nodes[id].b >= 0 { syntax_error("several names need values"); }
    // A written reference type can take the address of what it is given.
    if nodes[id].c >= 0 && nodes[nodes[id].c].kind == N_TREF && nodes[id].a >= 0 { note(nodes[id].a, E_ADDRESS, 0); }
    return id;
}

recursive fn mentions(type_node: i64, name: i32) -> bool {
    let n = nodes[type_node]; if n.kind == N_TNAME && n.name == name || n.a >= 0 && mentions(n.a, name) { return true; }
    if n.kind == N_TNAME { var b: i64 = n.b; while b >= 0 { if mentions(b, name) { return true; } b = nodes[b].next; } } return false;
}
// Functions that others return from, which are not inside of them, and the
// functions around the text that is read.
var far_names: i32[>..] = [];
// Only the library does that so far: nothing else is in the way then, except
// blocks, because the library does not know the program's functions.
var far_everywhere: bool = false;
fn leaves_far(name: i32, at: i64) { if !sources[source_of(at)].library { far_everywhere = true; } for n in far_names { if n == name { return; } } far_names.push(name); }
fn ends_in_call(body: i64) -> bool { if body < 0 || (nodes[body].flags & F_TAIL) == 0 { return false; } var s: i64 = nodes[body].b; while nodes[s].next >= 0 { s = nodes[s].next; } return nodes[s].kind == N_CALL; }
recursive fn arms_end_in_value(first: i64) -> bool { var a = first; while a >= 0 { let n = nodes[a]; if if n.kind == N_ARM { ends_in_value(n.b) } else { arms_end_in_value(n.b) || n.kind == N_CONSTIF && arms_end_in_value(n.c) } { return true; } a = n.next; } return false; }
// Whether the text of a function without a written result ends in a value.
recursive fn ends_in_value(node: i64) -> bool {
    if node < 0 { return false; } let n = nodes[node];
    if n.kind == N_BLOCK || n.kind == N_LOOP {
        var b: i64 = if n.kind == N_LOOP || (n.flags & F_EARLY) != 0 { n.c } else { -1 }; while b >= 0 { if nodes[b].a >= 0 { return true; } b = nodes[b].b; } if n.kind == N_LOOP || (n.flags & F_TAIL) == 0 { return false; }
        var s: i64 = n.b; while s >= 0 && nodes[s].next >= 0 { s = nodes[s].next; } return ends_in_value(s);
    }
    if n.kind == N_IF { return n.c >= 0 && (ends_in_value(n.b) || ends_in_value(n.c)); }
    if n.kind == N_MATCH { return arms_end_in_value(n.b); } if n.kind == N_CONSTIF { return ends_in_value(n.b) || ends_in_value(n.c); } if n.kind == N_CONSTFOR { return ends_in_value(n.b); }
    return n.kind < N_BLOCK && n.kind != N_CALL || n.kind == N_BINARY || n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_SLICE;
}
var open_names: i32[>..] = [];
recursive fn parse_function(outer: i32) -> i64 {
    var flags = outer; let line = tok.line; var symbol: i32 = -1; var trusted = false; var plain = true; var lanes = false; var said = false; var reason = Old { -1, 0, 0 };
    loop {
        if is_word(W_INLINE) { flags |= FN_INLINE; next_token(); }
        else if is_word(W_CHECKFREE) || is_word(W_TRUSTED) || is(K_SIMD) { if is_word(W_TRUSTED) { if trusted { syntax_error("`trusted` stands here twice"); } trusted = true; } else { if !is(K_SIMD) { flags |= FN_CHECKFREE; free_used = true; } plain = false; } if is(K_SIMD) { lanes = true; } next_token(); }
        else if is_word(W_DEPRECATED) { next_token(); flags |= FN_DEPRECATED; if is(T_STRING) { reason.start = tok.value as i32; reason.len = tok.len as i32; next_token(); } }
        else if accept(K_EXPORT) { flags |= FN_EXPORT; if is(T_STRING) { symbol = intern(strings[tok.value..tok.value + tok.len]) as i32; next_token(); } }
        else if accept(K_EXTERN) { flags |= FN_EXTERN; said = true; if is(T_STRING) { if !tentative && !from_outside(tok.start) { first_warnings.push(Warned { tok.start as i32, WARN_SYMBOL }); } symbol = intern(strings[tok.value..tok.value + tok.len]) as i32; next_token(); } }
        else if accept(K_RECURSIVE) { flags |= FN_RECURSIVE; }
        else if is_word(W_CORO) { flags |= FN_CORO; next_token(); }
        else { break; }
    }
    if (flags & FN_EXTERN) != 0 && (said && (outer & FN_EXTERN) != 0 || is(K_THREADFN) || trusted || !plain || (flags & (FN_INLINE | FN_EXPORT)) != 0) || (flags & FN_INLINE) != 0 && ((flags & (FN_EXPORT | FN_RECURSIVE)) != 0 || lanes || is(K_THREADFN)) { syntax_error("these words can't stand together in front of a function"); }
    let coro = (flags & FN_CORO) != 0; if coro && (flags & (FN_EXTERN | FN_EXPORT | FN_RECURSIVE | FN_INLINE) != 0 || is(K_THREADFN)) { syntax_error("these words can't stand in front of a coroutine"); }
    let thread = is(K_THREADFN); if thread { threaded = true; next_token(); } else { expect(K_FN, "expected a declaration"); }
    // `fn ::name`: as if written outside of the namespace.
    let bare = accept(T_SCOPE); var name = expect_name(); let within = space; if bare { space = -1; }
    if accept(T_SCOPE) { if outer == 0 { syntax_error("a function inside another has no namespace"); } check_space(name); space = name; name = expect_name(); }
    var generics: i32 = -1; var last: i32 = -1;
    if accept(T_LT) {
        while !is(T_GT) { let g = add(N_PARAM); if tok.kind == K_BOOL + 5 { next_token(); nodes[g].op = 1; } let id = expect_name(); nodes[g].name = id; if accept(T_COLON) { parse_type(); } link(generics, last, g); if twice(generics, g) { syntax_error("two type parameters have the same name"); } if !accept(T_COMMA) { break; } }
        close_angle(); flags |= FN_GENERIC;
    }
    var generics_last = last;
    let first_event = events.len; returns_value = false; returns_from = false;
    expect(T_LPAREN, "expected ("); said_linear = false; let params = parse_params(T_RPAREN); expect(T_RPAREN, "expected )");
    var results: i32 = -1; last = -1; var yields: i32 = -1; var resumes: i32 = -1;
    if accept(T_ARROW) { loop { link(results, last, parse_type()); if !accept(T_COMMA) { break; } } }
    if coro { if name == W_MAIN { syntax_error("main cannot be a coro fn"); } if is_word(W_YIELD) { next_token(); yields = parse_type() as i32; } if is_word(W_RESUME) { next_token(); resumes = parse_type() as i32; } if said_linear { syntax_error("what a coroutine keeps can't be linear"); } }
    if said_linear && thread { syntax_error("a linear value can't go to another thread"); } if trusted { flags |= FN_TRUSTED; }
    var count: i32 = 0; var required: i32 = 0; var p = params;
    if thread { while p >= 0 { if nodes[p].b >= 0 { syntax_error("the parameters of a `thread_fn` have no defaults"); } if nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TFN { syntax_error("another thread cannot get a function"); } p = nodes[p].next; } p = params; }
    while p >= 0 { count++; if nodes[p].a < 0 {
            if coro { syntax_error("the parameters of a coroutine need types"); }
            flags |= FN_GENERIC;
            // Calls to a recursive function are never expanded: such a parameter gets a type parameter of its own.
            if (flags & FN_RECURSIVE) != 0 {
                var s: u8[>..] = []; s.append("type of "); s.append(name_text(nodes[p].name)); let id = intern(s) as i32;
                let g = add(N_PARAM); nodes[g].name = id; nodes[g].flags = F_REF; var end: i64 = generics_last; if end >= 0 { nodes[end].next = g as i32; } else { generics = g as i32; } generics_last = g as i32;
                let t = add(N_TNAME); nodes[t].name = id; nodes[p].a = t as i32; nodes[p].flags = F_VAR;
            }
        } if nodes[p].b < 0 { required = count; } p = nodes[p].next; }
    var f = Fn { name: if outer == 0 { name } else { qualify(space, name) }, space: space, flags: flags, line: line, params: params, param_count: count, required: required,
                 results: results, generics: generics, first_event: first_event as i32, symbol: symbol };
    if (flags & FN_EXTERN) != 0 {
        let of = sources[reading].package; if of >= 0 && packages[of].main_thread { f.flags |= FN_ONE_THREAD; }
        if symbol < 0 { f.symbol = name; }
        if accept(T_ASSIGN) { if !is(T_STRING) { syntax_error("the name of a symbol is a text"); return -1; } if symbol >= 0 { syntax_error("the symbol has a name already"); return -1; } f.symbol = intern(strings[tok.value..tok.value + tok.len]) as i32; next_token(); }
        if (f.flags & FN_LIBRARY) == 0 { check_symbol(f.symbol, f.line); } if f.generics >= 0 { syntax_error("a function of another language has no type parameters"); }
        expect(T_SEMI, "expected ;");
    } else {
        f.body_at = tok.start as i32; f.body_line = tok.line;
        if !is(T_LCURLY) { syntax_error("expected {"); }
        else {
            let m = mark(); skip_body(); for at in leaves_to { let to = word_at(at); if to >= 0 && to != name { leaves_far(to, at); } } f.body_len = (tok.start - m.token.start) as i32;
            if outer == 0 || (flags & (FN_INLINE | FN_GENERIC)) != 0 || f.body_len < EXPAND_BELOW || body_leaves || body_returns && results < 0 {
                rewind(m); open_names.push(name); let around = in_coro; in_coro = if coro { 1 } else { 0 }; f.body = parse_block() as i32; in_coro = around; open_names.pop(); f.flags |= FN_PARSED;
            } else { next_token(); }
        }
    }
    f.last_event = events.len as i32; if returns_from { f.flags |= FN_LEAVES; } if results < 0 && (returns_value || ends_in_value(f.body)) { f.flags |= FN_VALUE; }
    p = generics; var position: i32 = 0;
    while p >= 0 {
        for e in first_event..events.len { if events[e].callee == E_CALL && events[e].name == nodes[p].name && f.block_param < 0 { f.block_param = position; } }
        var q = params; if f.loose_param < 0 { f.loose_param = position; } while q >= 0 { if nodes[q].a >= 0 && mentions(nodes[q].a, nodes[p].name) { f.loose_param = -1; } q = nodes[q].next; }
        position++; p = nodes[p].next;
    }
    space = within;
    if name == W_FORMAT && count == 2 { hooked = true; if outer != 0 { f.flags |= FN_RECURSIVE; } let second: i64 = nodes[nodes[params].next].a; if second >= 0 && nodes[second].kind == N_TREF && (nodes[second].flags & F_CONST) == 0 { hook_writes = true; } }
    if outer == 0 { f.space = within; inner = f; return -1; }
    // The `main` of an imported file is for running that alone.
    if f.name != W_MAIN || names[W_MAIN].fns < 0 || source_of(tok.start) == 0 { f.next = names[f.name].fns; names[f.name].fns = fns.len as i32; } if (flags & FN_DEPRECATED) != 0 { reason.f = fns.len as i32; old_functions.push(reason); }
    if coro { return declare_coroutine(f, yields, resumes); }
    fns.push(f);
    return fns.len - 1;
}
// A coroutine is two functions: one has its name and parameters, the other runs its text.
// Its name is also that of a struct, whose fields are the parameters.
fn declare_coroutine(given: Fn, yields: i32, resumes: i32) -> i64 {
    var f = given; var first: i32 = -1; var last: i32 = -1; var p = f.params; let at = globals.len as i32;
    while p >= 0 { let field = add(N_FIELD); nodes[field].line = nodes[p].line; nodes[field].at = nodes[p].at; nodes[field].name = nodes[p].name; nodes[field].a = nodes[p].b; nodes[field].b = nodes[p].a; link(first, last, field); p = nodes[p].next; }
    f.flags &= ~(FN_VALUE | FN_LEAVES | FN_GENERIC); f.frame = at; f.yields = yields; f.resumes = resumes; let run = fns.len as i32 + 1;
    declare(Global { kind: G_STRUCT, name: f.name, space: f.space, line: f.line, at: if f.params >= 0 { nodes[f.params].at } else { f.body_at }, first: first, generics: f.generics, coro: run }); coroutines = true;
    var body = f; body.flags = f.flags & ~(FN_CORO | FN_DEPRECATED) | FN_RESUME; body.params = -1; body.next = -1; body.required = 0; body.param_count = if resumes >= 0 { 2 } else { 1 }; body.results = -1; body.block_param = -1; body.loose_param = -1;
    f.body = -1; f.body_len = 0; fns.push(f); fns.push(body); return fns.len - 1;
}
var coroutines: bool = false;      // the program has some
// What is right, but could be meant otherwise or written better.
struct Warned { at: i32, kind: u8, a: i32 = 0, b: i32 = 0 }
let WARN_SYMBOL: u8 = 1;      // the name of an extern function's symbol stands in front
let WARN_OLD: u8 = 2;         // a deprecated function; its text is at a to b
let WARN_SAME: u8 = 3;        // `as` a type that it has
let WARN_WIDER: u8 = 4;       // `as` a type that it becomes anyway
let WARN_ALWAYS: u8 = 5;      // compares all values of type a with the same result
let WARN_LINK: u8 = 6;        // `&` for a field that is a reference
let WARN_QUEUE: u8 = 7;       // type a is received here
let WARN_SENT: u8 = 8;        // and sent here
let WARN_TEXT: u8 = 9;        // the text from a, b bytes long
var first_warnings: Warned[>..] = [];
struct Old { f: i32, start: i32, len: i32 }
// The functions from `first` to `last` are in a library that a native program opens itself.
struct OfLibrary { name: i32, first: i32, last: i32 }
var library_functions: OfLibrary[>..] = [];
var old_functions: Old[>..] = [];
// What C can call.
fn check_symbol(symbol: i64, line: i32) {
    let s = name_text(symbol); var good = s.len > 0 && (s[0] < '0' || s[0] > '9'); for c in s { if !(c == '_' || c >= '0' && c <= '9' || c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z') { good = false; } } let word = str(" ", s, " ");
    if !good || find(" auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while ", word) >= 0 { syntax_error(str("C has no function with this name: `", s, "`")); }
}
// Nobody here can change what a repository has.
fn from_outside(at: i64) -> bool { let s = sources[source_of(at)]; return s.library || s.package >= 0 && packages[s.package].url_len > 0; }
fn source_library(at: i64) -> bool { return sources[source_of(at)].library; }
var said_spaces: i32[>..] = [];
fn check_space(name: i32) { said_spaces.push(name); if names[name].alias && space_named(name) != name { syntax_error("this is another name for a namespace, which a declaration can't use"); } }
fn declare(g: Global) -> i64 {
    let before = names[g.name].global; let is_type = g.kind >= G_STRUCT && g.kind <= G_ALIAS;
    // A type and a variable or constant can have the same name.
    if before >= 0 && is_type != (globals[before].kind >= G_STRUCT && globals[before].kind <= G_ALIAS) { names[g.name].type_too = if is_type { globals.len as i32 } else { before }; if is_type { globals.push(g); return globals.len - 1; } }
    else if before >= 0 && source_library(globals[before].at) == source_library(g.at) { also(SAY_NOTE, "previously declared", name_place(globals[before].at, g.name)); error_at(name_place(g.at, g.name), str("duplicate declaration in this scope: `", name_text(g.name), "`")); }
    names[g.name].global = globals.len as i32; globals.push(g); return globals.len - 1; }
recursive fn parse_fields(first: i32&) {
    var last: i32 = -1;
    while !is(T_RCURLY) && !is(T_EOF) {
        let field = add(N_FIELD); link(first, last, field);
        if accept(K_PAD) { nodes[field].flags = F_PADDING; if is(T_INT) { nodes[field].value = tok.value; next_token(); } else { nodes[field].flags |= F_EARLY; } }
        else {
            if accept(K_CONST) { nodes[field].flags = F_CONST; } else if accept(K_LET) { nodes[field].flags = F_VAR; }
            let name = expect_name(); nodes[field].name = name; expect(T_COLON, "expected :");
            let written = parse_type(); nodes[field].b = written as i32;
            if accept(T_ASSIGN) { let value = parse_inner(false); nodes[field].a = value; }
        }
        if !accept(T_COMMA) { break; }
    }
}
// The name that a declaration gives, with its namespace: `::name` has none.
fn declared_name() -> i32 {
    if accept(T_SCOPE) { space = -1; return expect_name(); } let name = expect_name(); if !accept(T_SCOPE) { return qualify(space, name); }
    check_space(name); space = name; return qualify(space, expect_name());
}
fn parse_file(id: i64) {
    let s = sources[id]; reading = id;
    lex_at = s.start + (if text[s.start] == 0xef && text[s.start + 1] == 0xbb && text[s.start + 2] == 0xbf { 3 } else { 0 }); lex_line = 1; space = -1; next_token();
    let library: i32 = if s.library { FN_LIBRARY } else { 0 };
    // Bit 30 tells a declaration from a function inside another.
    let outer: i32 = library | (1 << 30); let first_one = globals.len + fns.len;
    while !is(T_EOF) {
        let line = tok.line; let at = tok.start as i32;
        if accept(K_IMPORT) {
            let relative: i32 = if accept(T_DOT) { 1 } else { 0 }; var path: u8[>..] = [];
            loop { if tok.kind == T_NAME || tok.kind >= KW { path.append(name_text(tok.value)); } next_token(); if !accept(T_DOT) { break; } path.push('/'); }
            var i = Import { start: strings.len, len: path.len, from: id, how: relative, at: at, line: line }; strings.append(path);
            if is_word(W_FROM) { next_token(); i.how = 2; i.folder = tok.value; i.folder_len = tok.len; expect(T_STRING, "expected a path"); }
            imports.push(i);
            expect(T_SEMI, "expected ;");
        } else if accept(K_NAMESPACE) {
            let name = expect_name(); if globals.len + fns.len > first_one { syntax_error("a namespace comes before all declarations"); }
            if accept(T_ASSIGN) { if space_named(name) != name { syntax_error("this name for a namespace is given twice"); } if name == space || is(T_NAME) && (tok.value == name || space_named(tok.value as i32) != tok.value) { syntax_error("this can't be another name for a namespace"); } space_aliases.push(SpaceAlias { id as i32, name, parse_path() }); names[name].alias = true; } else { if space >= 0 { syntax_error("the file has a namespace already"); } check_space(name); space = name; }
            expect(T_SEMI, "expected ;");
        } else if is(K_STRUCT) || is(K_ENUM) || is_word(W_ROOT) {
            let root = is_word(W_ROOT); if root { next_token(); }
            let kind = if is(K_ENUM) { G_ENUM } else { G_STRUCT }; next_token();
            let within = space; let name = declared_name();
            var g = Global { kind: kind, root: root, name: name, space: space, line: line, at: at }; space = within;
            if accept(T_LT) { var last: i32 = -1; while is(T_NAME) { let p = add(N_PARAM); let n = expect_name(); nodes[p].name = n; link(g.generics, last, p); if twice(g.generics, p) { syntax_error("two type parameters have the same name"); } if !accept(T_COMMA) { break; } } close_angle(); }
            expect(T_LCURLY, "expected {");
            if kind == G_STRUCT { parse_fields(g.first); }
            else {
                var last: i32 = -1;
                while !is(T_RCURLY) && !is(T_EOF) {
                    let variant = add(N_TNAME); let n = expect_name(); nodes[variant].name = n;
                    if accept(T_LCURLY) { var fields: i32 = -1; parse_fields(fields); nodes[variant].b = fields; expect(T_RCURLY, "expected }"); }
                    link(g.first, last, variant); if !accept(T_COMMA) { break; }
                }
            }
            expect(T_RCURLY, "expected }"); declare(g);
        } else if accept(K_TYPE) {
            let within = space; let name = declared_name(); expect(T_ASSIGN, "expected ="); let written = parse_type();
            declare(Global { kind: G_ALIAS, name: name, space: space, line: line, at: at, type_node: written as i32 }); space = within; expect(T_SEMI, "expected ;");
        } else if is(K_CONST) && const_word() == 2 { let check = parse_const_assert(); outer_checks.push(OuterCheck { check, space });
        } else if is(K_EXTERN) && next_is_text() {
            // Functions of a library.
            let m = mark(); next_token(); let library = intern(strings[tok.value..tok.value + tok.len]) as i32; next_token(); if !is(T_LCURLY) { rewind(m); parse_function(outer); continue; } next_token();
            let first = fns.len as i32; while !is(T_RCURLY) && !is(T_EOF) { parse_function(outer | FN_EXTERN); } library_functions.push(OfLibrary { library, first, fns.len as i32 }); expect(T_RCURLY, "expected }");
        } else if is(K_LET) || is(K_VAR) || is(K_CONST) || is(K_REUSABLE) {
            var pool: u8 = 0; if accept(K_REUSABLE) { pool = 1; if accept(T_LBRACK) { next_token(); pool = 2; } }
            let mutable = is(K_VAR); let kept = is(K_CONST); next_token();
            let within = space; let name = declared_name();
            var g = Global { kind: if mutable { G_VAR } else { G_CONST }, flags: if kept { F_CONST } else { 0 }, name: name, space: space, line: line, at: at };
            space = within;
            if accept(T_COLON) { let written = parse_type(); g.type_node = written as i32; }
            if accept(T_ASSIGN) { let from = events.len; g.value = parse_inner(false); for e in events[from..] { if e.callee >= 0 || e.callee == E_CALL { g.acts = true; } } }
            if g.value < 0 && !mutable && pool == 0 { syntax_error("let and const globals require an initializer"); }
            g.pool = pool; expect(T_SEMI, "expected ;"); declare(g);
        } else { parse_function(outer); }
    }
}
// Reads the body of a function that was only skipped so far.
fn parse_body(f: i64) {
    lex_at = fns[f].body_at; lex_line = fns[f].body_line; space = fns[f].space; if space_aliases.len > 0 { reading = source_of(lex_at); }
    next_token();
    let first = events.len as i32; returns_from = false; in_coro = if (fns[f].flags & FN_RESUME) != 0 { 1 } else { 0 };
    let told = errors; var body = parse_block(); in_coro = 0;
    // What can't be read does nothing and never ends, so that nothing else is said about it.
    if errors > told { let around = add(N_LOOP); let inside = add(N_BLOCK); nodes[around].b = inside as i32; nodes[around].value = first as i64 << 32 | first; body = add(N_BLOCK); nodes[body].b = around as i32; events.resize(first); }
    bodies[f] = Body { body as i32, first, events.len as i32 };
}
