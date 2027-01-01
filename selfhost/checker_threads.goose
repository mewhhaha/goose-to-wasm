import model;
import checker;
import parallel;

// Checking function bodies on several threads.
//
// A function is checked after every function it can reach, except for those
// that reach it back: such a group is checked by one thread. What a function
// can reach is read from the names in it, so it is known before any check.
// The threads share the program's and the checker's tables. Each appends to
// its own blocks of the tables that grow with every function; types, tokens
// and functions made on demand are added under a lock.
//
// The order in which the functions get checked depends on the timing. Each
// function's record of what it used, and of its warnings, does not. Going
// through these records from the program's roots gives the order in which one
// thread would have met the functions (check_replay).
//
// A program with an error is checked again by one thread, which reports it.

let CHECK_USE: i64 = 0; // value: the symbol of a function whose check this one needs
let CHECK_BACK: i64 = 3; // the same, of a function whose check was going on: a cycle
let CHECK_ORDER: i64 = 4; // the same, of one that got its place in the program's order
let CHECK_NESTED: i64 = 6; // the same, of one that was declared inside the function
let CHECK_COPIED: i64 = 8; // value: the node of a function that a const for made
let CHECK_WARNING: i64 = 1; // value: a warning's index
let CHECK_INSTANCE: i64 = 2; // value: a new instance's node

let CHECK_DEFER: i64 = 9; // value: a defer in the function
let CHECK_MENTION: i64 = 10; // the same, with the symbol of a local of the function that it names
let CHECK_NEED: i64 = 11; // value: a function that is left by a return from another one, the token
let CHECK_FOUND: i64 = 7; // value: what the program has because of this function, FOUND_* bits
let CHECK_SITE: i64 = 5; // the same, of a function made for an operator, with the token of the operator
let FOUND_OPTIONAL_OPERAND: i64 = 1;
let FOUND_INLINE_CHECKFREE: i64 = 2;
let FOUND_UNSAFE_REF_CAST: i64 = 4;
let FOUND_INEXACT_REF_CAST: i64 = 8;
struct CheckEvent { function: i32, kind: i32, value: i32, next: i32 = -1, token: i32 = -1 }
struct CheckUse { function: i32 = -1, symbol: i32 = -1, kind: i32 = -1 }
let CHECK_USES: i64 = 1024;

let CHECK_SHARE_SCOPES: i64 = 1024;
let CHECK_SHARE_ROOTS: i64 = 1024;
let CHECK_SHARE_EFFECTS: i64 = 256;
let CHECK_SHARE_RETURNS: i64 = 256;
let CHECK_NO_LIMIT: i64 = 1 << 40;

// The groups of functions, called units, in an order in which each comes after what it reaches.
root struct CheckPlan {
    declarations: i64 = 0,
    // By symbol: its unit, or -1.
    unit: i32[>..] = [],
    first: i32[>..] = [], members: i32[>..] = [],
    // The units that wait for a unit, and how many it still waits for.
    user_first: i32[>..] = [], users: i32[>..] = [], waits: i32[>..] = [],
    // The units with the most work after them go first: a bit for each rank that is ready.
    rank: i32[>..] = [], by_rank: i32[>..] = [], ready: u64[>..] = [],
    left: i64 = 0, failed: bool = false,
    // By the number of names: the work of all units, and of the longest row that has to go one by one.
    work: i64 = 0, longest: i64 = 0,
}
struct CheckShare {
    worker: i64, workers: i64,
    // How often this thread has taken lock 1.
    held: i64 = 0,
    scopes: ShareCursor, roots: ShareCursor, effects: ShareCursor, returns: ShareCursor,
    events: CheckEvent[>..]&, uses: CheckUse[>..]&, checked: i32[>..]&, warnings: Diagnostic[>..]&,
    plan: CheckPlan&, unit: i64 = -1,
}
root struct CheckReplay {
    // By function symbol: its first record. By symbol: whether it is in the program's function order.
    // Pairs of a function made for an operator and the token that only it has. It
    // gets the place of the first operator that uses the function (check_site).
    owned: i32[>..] = [], token_copies: i32[>..] = [], own_token: i32[>..] = [],
    // By symbol: whether it is being gone through.
    events: CheckEvent[>..] = [], heads: i32[>..] = [], checked: i32[>..] = [], entered: bool[>..] = [], ordered: bool[>..] = [], active: bool[>..] = [],
    // A cycle of functions was entered at another function than one thread would have.
    differs: bool = false,
    warnings: Diagnostic[>..] = [], messages: u8[>..] = [],
    // The scopes that the threads made start here.
    first_scope: i64 = 0, last_scope: i64 = 0, first_symbol: i64 = 0, workers: i64 = 0,
}

fn gp_grow_check_scopes(arr: CheckScope[>..]&, new_len: i64) { while arr.len < new_len { arr.push(CheckScope { parent: -1, function_node: -1 }); } }
fn gp_grow_check_roots(arr: CheckRoot[>..]&, new_len: i64) { while arr.len < new_len { arr.push(CheckRoot { value: -1, root: -1 }); } }
fn gp_grow_check_effects(arr: CheckEffect[>..]&, new_len: i64) { while arr.len < new_len { arr.push(CheckEffect { function_node: -1, root: -1, kind: 0 }); } }
fn gp_grow_check_returns(arr: CheckReturnRoot[>..]&, new_len: i64) { while arr.len < new_len { arr.push(CheckReturnRoot { function_node: -1, index: -1, root: -1 }); } }

// Lock 1 guards what is made on demand: instances, synthetic functions, layouts.
fn check_lock(c: Checker&) {
    let share = c.share; if share == null { return; }
    if share.held == 0 { gp_pool_lock(1); }
    share.held++;
}
fn check_unlock(c: Checker&) {
    let share = c.share; if share == null { return; }
    share.held--;
    if share.held == 0 { gp_pool_unlock(1); }
}
// A scope with more than four names that another thread made: its names aren't in this one's table.
fn check_foreign_scope(c: Checker&, scope: i64) -> bool {
    let records = c.records; if scope < records.first_scope { return false; }
    let share = c.share; if share == null { return scope < records.last_scope; }
    return ((scope - records.first_scope) / CHECK_SHARE_SCOPES) % records.workers != share.worker;
}
fn check_lookup_foreign_scope(p: Program&, c: Checker&, token: i64, scope: i64, hash: i32, role: i64) -> i64 {
    var id = c.link_scopes.len;
    while id > c.records.first_symbol {
        id--;
        if c.link_scopes[id] != scope || c.name_hashes[id] != hash { continue; }
        let symbol: const Symbol& = p.symbols[id];
        if hash >= 0 && !same_name(p, symbol.name_token, token) { continue; }
        if role == 0 || (symbol.flags & role) != 0 { return id; }
        if role == S_FUNCTION && symbol.node >= 0 {
            let kind = p.nodes[symbol.node].kind;
            if (symbol.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) == 0 && kind != N_NAMESPACE || kind == N_TYPE_PARAM { return id; }
        }
    }
    return -1;
}
fn check_share_fail(c: Checker&) {
    let share = c.share; if share != null { share.plan.failed = true; }
}
fn check_share_scope(c: Checker&) -> i64 {
    let share = c.share; if share == null { return c.scopes.len; }
    if share.scopes.at == share.scopes.stop {
        share_take(share.scopes, share.worker, share.workers);
        if share.scopes.stop > c.scopes.len {
            gp_pool_lock(0);
            if share.scopes.stop > c.scopes.len { gp_grow_check_scopes(c.scopes, share.scopes.stop * 3 / 2); }
            gp_pool_unlock(0);
        }
    }
    return share.scopes.at;
}
fn check_share_root(c: Checker&, item: CheckRoot) -> i64 {
    let share = c.share; if share == null { return -1; }
    if share.roots.at == share.roots.stop {
        share_take(share.roots, share.worker, share.workers);
        if share.roots.stop > c.roots.len {
            gp_pool_lock(0);
            if share.roots.stop > c.roots.len { gp_grow_check_roots(c.roots, share.roots.stop * 3 / 2); }
            gp_pool_unlock(0);
        }
    }
    let id = share.roots.at; share.roots.at++; c.roots[id] = item; return id;
}
fn check_share_effect(c: Checker&, item: CheckEffect) -> i64 {
    let share = c.share; if share == null { return -1; }
    if share.effects.at == share.effects.stop {
        share_take(share.effects, share.worker, share.workers);
        if share.effects.stop > c.effects.len {
            gp_pool_lock(0);
            if share.effects.stop > c.effects.len { gp_grow_check_effects(c.effects, share.effects.stop * 3 / 2); }
            gp_pool_unlock(0);
        }
    }
    let id = share.effects.at; share.effects.at++; c.effects[id] = item; return id;
}
fn check_share_return(c: Checker&, item: CheckReturnRoot) -> i64 {
    let share = c.share; if share == null { return -1; }
    if share.returns.at == share.returns.stop {
        share_take(share.returns, share.worker, share.workers);
        if share.returns.stop > c.return_roots.len {
            gp_pool_lock(0);
            if share.returns.stop > c.return_roots.len { gp_grow_check_returns(c.return_roots, share.returns.stop * 3 / 2); }
            gp_pool_unlock(0);
        }
    }
    let id = share.returns.at; share.returns.at++; c.return_roots[id] = item; return id;
}

// The function being checked uses a function: in a thread's part this is
// recorded, and otherwise the function gets its place in the program's order.
inline fn check_note_use(p: Program&, c: Checker&, symbol: i64, how: i64 = ORDER_MADE) {
    if c.share != null || c.replay != null { check_note_use_slow(p, c, symbol, how); }
}
fn check_note_use_slow(p: Program&, c: Checker&, symbol: i64, how: i64) {
    let share = c.share;
    if share != null { check_share_use(c, share, symbol, if how == ORDER_NESTED { CHECK_NESTED } else { CHECK_ORDER }); return; }
    let replay = c.replay;
    if replay != null { check_order(p, replay, c.declarations_count, symbol, how); }
}
fn check_note_copied(p: Program&, c: Checker&, node: i64) {
    if c.share != null { check_event(c, c.function_node, CHECK_COPIED, node); }
    else if c.replay != null { p.function_order.push(node * 4 + ORDER_COPIED); }
}
// The functions that render a value get their places when the first call for one
// is checked: each before those that it calls.
fn check_note_helpers(p: Program&, c: Checker&, helpers: CheckList&) {
    var seen: bool[>..] = []; seen.resize(c.render_cache.len, false); var work: i64[>..] = []; var called: i64[>..] = [];
    for index in 0..helpers.count {
        work.push(check_list_at(c, helpers, index));
        while work.len > 0 {
            let at = work.pop(); if seen[at] { continue; }
            seen[at] = true; let key = c.render_cache[at]; check_note_use(p, c, p.nodes[key.helper].symbol);
            called.clear(); var use = key.uses;
            while use >= 0 { called.push(c.render_uses[use].key); use = c.render_uses[use].next; }
            while called.len > 0 { work.push(called.pop()); }
        }
    }
}
fn check_share_use(c: Checker&, share: CheckShare&, symbol: i64, kind: i64, token: i64 = -1) {
    let slot = (symbol * 31 + c.function_node + kind) & (CHECK_USES - 1);
    let seen: CheckUse& = share.uses[slot];
    if seen.function == c.function_node && seen.symbol == symbol && seen.kind == kind { return; }
    seen.function = c.function_node as i32; seen.symbol = symbol as i32; seen.kind = kind as i32;
    check_event(c, c.function_node, kind, symbol, token);
}
// The place that a function for an operator gets.
fn check_own_token(p: Program&, c: Checker&, token: i64) -> i64 { if c.share == null { return token; } return add_token(p, p.tokens[token]); }
fn check_site(p: Program&, c: Checker&, symbol: i64, token: i64) {
    let share = c.share;
    if share != null { check_share_use(c, share, symbol, CHECK_SITE, token); return; }
    let replay = c.replay; if replay == null || symbol >= replay.own_token.len || replay.ordered[symbol] { return; }
    let own = replay.own_token[symbol]; if own >= 0 { p.tokens[own] = p.tokens[token]; }
}
fn check_event(c: Checker&, function_node: i64, kind: i64, value: i64, token: i64 = -1) {
    let share = c.share;
    if share != null && function_node >= 0 { share.events.push(CheckEvent { function: function_node as i32, kind: kind as i32, value: value as i32, token: token as i32 }); }
}
fn check_order(p: Program&, replay: CheckReplay&, declarations: i64, symbol: i64, how: i64 = ORDER_MADE) {
    if symbol < declarations { return; }
    if symbol >= replay.ordered.len { replay.ordered.resize(p.symbols.len + 1024, false); }
    if replay.ordered[symbol] { return; }
    replay.ordered[symbol] = true;
    // To make an instance is to read the body of what it is an instance of.
    let node: i64 = p.symbols[symbol].node;
    if how == ORDER_MADE && node >= 0 {
        let origin = node_origin(p, node); if origin >= 0 { let of: i64 = p.nodes[origin].symbol; if of >= 0 && of < declarations { p.function_order.push(of * 4 + ORDER_ENTERED); } }
    }
    p.function_order.push(symbol * 4 + how);
}
fn check_entered(p: Program&, c: Checker&, symbol: i64) {
    if symbol >= 0 && symbol < c.declarations_count { p.function_order.push(symbol * 4 + ORDER_ENTERED); }
}
// A call in a thread's part. The function has been checked, or belongs to the
// same unit, unless its name couldn't be seen beforehand.
recursive fn check_function_shared(p: Program&, c: Checker&, function_node: i64) {
    let share = c.share; if share == null { return; }
    let symbol = p.nodes[function_node].symbol;
    if symbol >= 0 {
        var kind = CHECK_USE;
        if (p.nodes[function_node].flags & F_CHECKED) == 0 {
            for i in 0..c.checking_count { if c.checking[i].function_node == function_node { kind = CHECK_BACK; break; } }
        }
        check_note_found(p, c, c.function_node);
        check_share_use(c, share, symbol, kind);
    }
    if p.nodes[function_node].type_id >= 0 && (p.nodes[function_node].flags & F_CHECKED) != 0 { return; }
    if symbol >= 0 && symbol < share.plan.declarations && (share.plan.unit[symbol] != share.unit || share.unit < 0) {
        check_share_fail(c); return;
    }
    check_note_found(p, c, c.function_node);
    let started = (p.nodes[function_node].flags & (F_CHECKED | F_GENERIC)) == 0;
    check_function_slow(p, c, function_node);
    if started && symbol >= 0 && (p.nodes[function_node].flags & F_CHECKED) != 0 { share.checked.push(symbol); }
    check_note_found(p, c, function_node);
}
// What was found since the last time is function_node's.
fn check_note_found(p: Program&, c: Checker&, function_node: i64) {
    let share = c.share; if share == null { return; }
    if p.warnings.len > 0 {
        // Another function can have the same warning, such as an instance of this one. Then both have a record.
        for warning in p.warnings { check_event(c, function_node, CHECK_WARNING, share.warnings.len); share.warnings.push(warning); }
        p.warnings.clear();
    }
    if !(p.has_optional_operand || p.saw_inline_checkfree || p.has_unsafe_ref_cast || !p.unsafe_ref_cast_exact) { return; }
    var found = 0;
    if p.has_optional_operand { found |= FOUND_OPTIONAL_OPERAND; }
    if p.saw_inline_checkfree { found |= FOUND_INLINE_CHECKFREE; }
    if p.has_unsafe_ref_cast { found |= FOUND_UNSAFE_REF_CAST; }
    if !p.unsafe_ref_cast_exact { found |= FOUND_INEXACT_REF_CAST; }
    check_event(c, function_node, CHECK_FOUND, found); check_nothing_found(p);
}
fn check_nothing_found(p: Program&) {
    p.has_optional_operand = false; p.saw_inline_checkfree = false;
    p.has_unsafe_ref_cast = false; p.unsafe_ref_cast_exact = true;
}
// A function that a thread has checked is now reached from the program.
recursive fn check_replay(p: Program&, c: Checker&, function_node: i64) {
    let replay = c.replay; if replay == null { return; }
    if c.in_unreached { c.unreached_marked.push(function_node); }
    p.nodes[function_node].flags |= F_REACHABLE;
    let symbol = p.nodes[function_node].symbol;
    if symbol < 0 || symbol >= replay.heads.len { return; }
    var at: i64 = replay.heads[symbol]; replay.active[symbol] = true; replay.entered[symbol] = true;
    check_entered(p, c, symbol);
    while at >= 0 {
        let event = replay.events[at]; at = event.next;
        if event.kind == CHECK_SITE { check_site(p, c, event.value, event.token); }
        else if event.kind == CHECK_ORDER { check_order(p, replay, c.declarations_count, event.value); }
        else if event.kind == CHECK_NESTED { check_order(p, replay, c.declarations_count, event.value, ORDER_NESTED); }
        else if event.kind == CHECK_COPIED { p.function_order.push((event.value as i64) * 4 + ORDER_COPIED); }
        else if event.kind == CHECK_USE || event.kind == CHECK_BACK {
            check_order(p, replay, c.declarations_count, event.value);
            if replay.active[event.value] != (event.kind == CHECK_BACK) { replay.differs = true; }
            let node = p.symbols[event.value].node;
            if node >= 0 && (p.nodes[node].flags & (F_CHECKED | F_REACHABLE)) == F_CHECKED { check_replay(p, c, node); }
        } else if event.kind == CHECK_WARNING {
            let warning = replay.warnings[event.value];
            warn_at(p, warning.source, warning.start, warning.end, replay.messages[warning.message_start..warning.message_start + warning.message_len]);
        } else if event.kind == CHECK_DEFER { check_note_defer(c, event.value, event.function); }
        else if event.kind == CHECK_MENTION { check_note_mention(c, event.value, event.token); }
        else if event.kind == CHECK_NEED { check_note_need(c, event.value, event.token); }
        else if event.kind == CHECK_FOUND {
            if (event.value & FOUND_OPTIONAL_OPERAND) != 0 { p.has_optional_operand = true; }
            if (event.value & FOUND_INLINE_CHECKFREE) != 0 { p.saw_inline_checkfree = true; }
            if (event.value & FOUND_UNSAFE_REF_CAST) != 0 { p.has_unsafe_ref_cast = true; }
            if (event.value & FOUND_INEXACT_REF_CAST) != 0 { p.unsafe_ref_cast_exact = false; }
        } else { check_join_instance(p, node_origin(p, event.value), event.value); }
    }
    replay.active[symbol] = false;
}
// A function that a thread checked, and that nothing in the program has led to.
fn check_only_by_thread(c: const Checker&, symbol: i64) -> bool { return symbol < c.records.entered.len && !c.records.entered[symbol]; }
// Later stages look for calls and declarations among all nodes.
fn check_forget_body(p: Program&, function_node: i64) {
    var work: i64[>..] = [function_node];
    while work.len > 0 {
        let id = work.pop(); let n = p.nodes[id];
        if id != function_node && n.next >= 0 { work.push(n.next); }
        // Functions within it have their own symbols in the list.
        if id != function_node && (n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS) { continue; }
        p.nodes[id].flags &= ~F_CHECKED;
        if n.kind == N_CALL || n.kind == N_NAME || n.kind == N_ARM || n.kind == N_PATTERN || n.kind == N_BLOCK { p.nodes[id].symbol = -1; }
        for child in [n.first, n.left, n.right, n.third] { if child >= 0 { work.push(child); } }
    }
}
// The names made from a token that has its place now. A function that nothing led
// to is as if it had not been checked.
fn check_replay_end(p: Program&, c: Checker&) {
    for symbol in c.records.checked {
        if !c.records.entered[symbol] { check_forget_body(p, p.symbols[symbol].node); }
    }
    let copies: const i32[>..]& = c.records.token_copies;
    for i in 0..copies.len / 2 {
        let like: const Token& = p.tokens[copies[2 * i + 1]]; let line = like.line; let source = like.source; let library = like.flags & TOK_LIB;
        let own: Token& = p.tokens[copies[2 * i]]; own.line = line; own.source = source; own.flags = own.flags & ~TOK_LIB | library;
    }
}
fn check_join_instance(p: Program&, original: i64, copy: i64) {
    p.nodes[original].flags |= p.nodes[copy].flags & (F_CAPTURE | F_NONLOCAL);
    if node_captures(p, original) < 0 { set_node_captures(p, original, node_captures(p, copy)); }
}

// What the names in a declaration refer to. Names that are found by one thread
// go to places; a symbol's names are places[first..first + count].
struct CheckNames { first: i32 = 0, count: i32 = 0, worker: i32 = 0 }
struct CheckBodyCtx {
    program: Program&, base: Checker&, stage: i64, plan: CheckPlan&,
    // By name: the last declaration that has it. By symbol: the one before.
    name_head: i32[>..]&, name_next: i32[>..]&,
    // By symbol: the least number of arguments, and the most times 256.
    arity: i32[>..]&,
    // The name of the program's functions that render a value, which every print, write and format can call. -1 without one.
    format_name: i64,
    names: CheckNames[>..]&, places: i32[>..]&, starts: i64[>..]&,
    nodes: ShareCursor, symbols: ShareCursor, extras: ShareCursor,
    scopes: ShareCursor, roots: ShareCursor, effects: ShareCursor, returns: ShareCursor,
    columns: CheckColumns&,
    events: CheckEvent[>..]&, warnings: Diagnostic[>..]&, messages: u8[>..]&,
    // By variable, the globals: where a thread's functions relied on its value, and where they let it be written.
    relied: i32[>..]&, exposed: i32[>..]&,
}
struct CheckBodyOut {
    places: i64 = 0, failed: bool = false,
    nodes: i64 = 0, symbols: i64 = 0, extras: i64 = 0, scopes: i64 = 0, roots: i64 = 0, effects: i64 = 0, returns: i64 = 0,
    expansion_nodes: i64 = 0, expansion_bindings: bool = false,
}
// By name: the last declaration in which it was collected, and the last that has a local of this name.
// Codes has a bit for each number of arguments that the name was collected with. Open has the brackets around a token.
root struct CheckNameMarks {
    used: i32[>..] = [], local: i32[>..] = [], codes: u32[>..] = [], open: CheckOpen[>..] = [],
    callee: i32 = -1, receiver: i32 = 0,
}
struct CheckOpen { callee: i32, arguments: i32 }
// A place is a name and a code: twice the number of arguments, plus one if a block follows.
let CHECK_CODES: i64 = 32;
let CHECK_ANY_CALL: i64 = 31;
fn check_name_marks(marks: CheckNameMarks&, count: i64) { marks.used.resize(count, -1); marks.local.resize(count, -1); marks.codes.resize(count, 0); }
let CHECK_NAMES_CHUNK: i64 = 32;

// The tokens of a declaration: up to the next one's, or the end of its source.
fn check_declaration_tokens(p: Program&, symbol: i64, declarations: i64) -> i64, i64 {
    let first: i64 = p.symbols[symbol].name_token;
    if first < 0 { return 0, 0; }
    let source: i64 = p.tokens[first].source; let end = p.sources[source].token_end;
    if first < p.sources[source].token_start || first >= end { return 0, 0; }
    if symbol + 1 < declarations {
        let next: i64 = p.symbols[symbol + 1].name_token;
        if next > first && next < end { return first, next; }
    }
    return first, end;
}
// Collect the names that can be a declaration's. A field, a parameter or a local
// that only looks like one would tie functions together that have nothing to do
// with each other, and so would a call with too few or too many arguments. A
// name that is missed here is met by check_function_shared.
fn check_find_names(p: Program&, ctx: const CheckBodyCtx&, first: i64, stop: i64, marks: CheckNameMarks&, stamp: i64, out: i32[>..]&) {
    let mark = stamp as i32; var signature = true; var before: i64 = T_EOF; marks.open.clear();
    for at in first..stop {
        let t: const Token& = p.tokens[at]; let kind: i64 = t.kind; let last = before; before = kind;
        if kind == T_IDENT {
            if t.text_start <= 0 { continue; }
            let name: i64 = t.text_start;
            if ctx.format_name >= 0 && name <= p.idents.entries.len {
                let builtin = p.idents.entries[name - 1].builtin;
                if builtin >= 0 && builtin <= 2 { check_found_name(marks, mark, ctx.format_name, CHECK_ANY_CALL, out); }
            }
            if name >= ctx.name_head.len || ctx.name_head[name] < 0 { continue; }
            let after: i64 = if at + 1 < stop { p.tokens[at + 1].kind } else { T_EOF };
            if after == T_LPAREN { marks.callee = name as i32; marks.receiver = if last == T_DOT { 1 } else { 0 }; continue; }
            if after != T_LT {
                if last == T_DOT { continue; }
                if after == T_COLON { if signature { marks.local[name] = mark; } continue; }
                if last == T_LET || last == T_VAR || last == T_FOR { marks.local[name] = mark; continue; }
                if marks.local[name] == mark { continue; }
            }
            check_found_name(marks, mark, name, CHECK_ANY_CALL, out);
        } else if kind == T_LPAREN || kind == T_LCURLY || kind == T_LBRACKET {
            if kind == T_LCURLY { signature = false; }
            marks.open.push(CheckOpen { callee: if kind == T_LPAREN { marks.callee } else { -1 }, arguments: marks.receiver }); marks.callee = -1; marks.receiver = 0;
        } else if kind == T_COMMA {
            if marks.open.len > 0 { marks.open[marks.open.len - 1].arguments += 1; }
        } else if kind == T_RPAREN || kind == T_RCURLY || kind == T_RBRACKET {
            if marks.open.len == 0 { continue; }
            let call = marks.open.pop(); if call.callee < 0 { continue; }
            var count: i64 = call.arguments; if last != T_LPAREN && last != T_COMMA { count++; }
            // A block after the call is another argument, or the body of an if.
            var code = min(count, CHECK_ANY_CALL / 2 - 1) * 2; if at + 1 < stop && p.tokens[at + 1].kind == T_LCURLY { code++; }
            check_found_name(marks, mark, call.callee, code, out);
        } else if kind == T_LAZY_BODY { signature = false; }
    }
}
fn check_found_name(marks: CheckNameMarks&, mark: i32, name: i64, code: i64, out: i32[>..]&) {
    if marks.used[name] != mark { marks.used[name] = mark; marks.codes[name] = 0; }
    let bit = (1 as u32) << code; if (marks.codes[name] & bit) != 0 { return; }
    marks.codes[name] |= bit; out.push((name * CHECK_CODES + code) as i32);
}
// The next declaration, from symbol on, that a place can mean.
fn check_place_symbol(ctx: const CheckBodyCtx&, symbol: i64, place: i64) -> i64 {
    var at = symbol; let code = place % CHECK_CODES; if code == CHECK_ANY_CALL { return at; }
    let count = code / 2;
    while at >= 0 {
        let least = ctx.arity[at] & 255; let most = ctx.arity[at] >> 8;
        if count >= least && count <= most || (code & 1) != 0 && count + 1 >= least && count < most { break; }
        at = ctx.name_next[at];
    }
    return at;
}
fn check_stage_names(ctx: const CheckBodyCtx&, out: CheckBodyOut[:], worker_id: i64, worker_count: i64) {
    let p = ctx.program; let declarations = ctx.plan.declarations;
    var marks = CheckNameMarks {}; check_name_marks(marks, ctx.name_head.len); var places: i32[>..] = [];
    let chunks = (declarations + CHECK_NAMES_CHUNK - 1) / CHECK_NAMES_CHUNK; var serial = 0;
    loop {
        var chunk = serial; if worker_count > 1 { chunk = gp_spmd_claim(chunks); } else if serial == chunks { chunk = -1; }
        if chunk < 0 { break; }
        serial++;
        for symbol in chunk * CHECK_NAMES_CHUNK..min(declarations, (chunk + 1) * CHECK_NAMES_CHUNK) {
            let first, stop = check_declaration_tokens(p, symbol, declarations); let from = places.len;
            // After its own name, which isn't a use.
            check_find_names(p, ctx, first + 1, stop, marks, symbol, places);
            ctx.names[symbol] = CheckNames { first: from as i32, count: (places.len - from) as i32, worker: worker_id as i32 };
        }
    }
    out[worker_id].places = places.len;
    gp_barrier();
    if worker_id == 0 {
        var total = 0;
        for i in 0..out.len { ctx.starts[i] = total; total += out[i].places; }
        gp_grow_i32(ctx.places, total);
    }
    gp_barrier();
    let start = ctx.starts[worker_id];
    for name, i in places { ctx.places[start + i] = name; }
}

fn check_plan_ready(plan: CheckPlan&, unit: i64) {
    let rank: i64 = plan.rank[unit]; plan.ready[rank >> 6] |= (1 as u64) << (rank & 63);
}
fn check_plan_take(plan: CheckPlan&) -> i64 {
    for word, i in plan.ready {
        if word == 0 { continue; }
        let rank = i * 64 + ctz(word) as i64;
        plan.ready[i] = word & (word - 1); return plan.by_rank[rank];
    }
    return -1;
}
fn check_stage_bodies(ctx: const CheckBodyCtx&, out: CheckBodyOut[:], worker_id: i64, worker_count: i64) {
    let plan = ctx.plan; let base = ctx.base;
    var node_share = TableShare { worker: worker_id, workers: out.len, nodes: ctx.nodes, symbols: ctx.symbols, extras: ctx.extras,
                                  check: ctx.columns, sites: ctx.columns.root_nodes, states: ctx.messages };
    var p: Program = ctx.program; p.share .= node_share;
    var diag_index = DiagnosticIndex {}; var messages: u8[>..] = []; var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = []; var noted: Diagnostic[>..] = [];
    var scan_marks: i64[>..] = []; var instantiations: InstantiationSite[>..] = [];
    p.diag_index .= diag_index; p.messages .= messages; p.diagnostics .= diagnostics; p.warnings .= warnings;
    p.type_scan_marks .= scan_marks; p.type_scan_stamp = 0; p.instantiation_stack .= instantiations; p.instantiation_depth = 0;
    var events: CheckEvent[>..] = []; var checked: i32[>..] = []; check_nothing_found(p); var uses: CheckUse[>..] = []; uses.resize(CHECK_USES, CheckUse {});
    var share = CheckShare { worker: worker_id, workers: out.len, scopes: ctx.scopes, roots: ctx.roots, effects: ctx.effects, returns: ctx.returns,
                             events: events, uses: uses, checked: checked, warnings: noted, plan: plan };
    var c = Checker {
        records: base.records, share: share,
        scopes: base.scopes, variable_lookup: base.variable_lookup, roots: base.roots, root_nodes: base.root_nodes,
        root_symbols: base.root_symbols, link_scopes: base.link_scopes, name_hashes: base.name_hashes,
        effects: base.effects, fn_lists: base.fn_lists, return_roots: base.return_roots,
        specializations: base.specializations, spec_originals: base.spec_originals, spec_hash_table: base.spec_hash_table,
        bindings: base.bindings, operation_functions: base.operation_functions, syntax_nodes: base.syntax_nodes,
        syntax_lookup: base.syntax_lookup, reparse_body_tok: base.reparse_body_tok, reparse_body_node: base.reparse_body_node,
        reparse_nodes: base.reparse_nodes, reparse_extra_slots: base.reparse_extra_slots,
        reparse_extra_direct: base.reparse_extra_direct, reparse_extras: base.reparse_extras, global_table: base.global_table,
        format_symbols: base.format_symbols, namespace_aliases: base.namespace_aliases,
        parameter_default_contexts: base.parameter_default_contexts, render_cache: base.render_cache, render_uses: base.render_uses, render_hooks: base.render_hooks,
        literal_uses: base.literal_uses, has_format_hooks: base.has_format_hooks, declarations_count: base.declarations_count,
    };
    c.scope_serial = base.scope_serial + (worker_id + 1) * (1 << 40); c.flow_clock = base.flow_clock; c.next_stamp = base.next_stamp;
    c.variables.append(base.variables); c.linear_variables.append(base.linear_variables); c.name_table.append(base.name_table);
    c.members.resize(8192, CheckMember {}); c.effect_table.resize(CHECK_INITIAL_BUCKETS, 0);
    c.active_names.resize(base.active_names.len, CheckActiveName {});
    gp_pool_lock(0);
    loop {
        if plan.left == 0 || plan.failed { gp_pool_wake(); break; }
        let unit = check_plan_take(plan);
        if unit < 0 { if worker_count == 1 { plan.failed = true; } else { gp_pool_wait(); } continue; }
        gp_pool_unlock(0);
        share.unit = unit;
        for at in plan.first[unit] as i64..plan.first[unit + 1] as i64 {
            let symbol = p.symbols[plan.members[at]]; c.scope = symbol.scope;
            if symbol.node >= 0 && p.nodes[symbol.node].kind == N_FUNCTION { check_function_shared(p, c, symbol.node); }
        }
        if diagnostics.len > 0 || node_share.full { plan.failed = true; }
        gp_pool_lock(0);
        plan.left--; var woken = plan.left == 0 || plan.failed;
        for at in plan.user_first[unit] as i64..plan.user_first[unit + 1] as i64 {
            let user: i64 = plan.users[at]; plan.waits[user] -= 1;
            if plan.waits[user] == 0 { check_plan_ready(plan, user); woken = true; }
        }
        if woken { gp_pool_wake(); }
    }
    // An array whose element type no use decided is an error.
    var undecided = false;
    for t in p.types { if t.kind == TY_ARRAY && t.element < 0 { undecided = true; break; } }
    if undecided {
        undecided = false;
        for v in c.variables {
            let ty = p.symbols[v.symbol].type_id;
            if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].element < 0 { undecided = true; break; }
        }
    }
    // Under the lock still: this thread's records and warnings join the others.
    let warning_base = ctx.warnings.len; let text_base = ctx.messages.len;
    ctx.messages.append(messages);
    for w in noted { var warning = w; warning.message_start += text_base; ctx.warnings.push(warning); }
    for v, at in c.variables {
        if at >= base.variables.len { break; }
        let use = max(v.literal_use, v.nonnegative_use);
        if use >= 0 { ctx.relied[at] = use as i32; }
        if v.writable_use >= 0 { ctx.exposed[at] = v.writable_use as i32; }
    }
    base.records.checked.append(checked);
    for e in events { var event = e; if event.kind == CHECK_WARNING { event.value += warning_base as i32; } ctx.events.push(event); }
    gp_pool_unlock(0);
    share_blank_nodes(p, node_share, node_share.nodes.at, node_share.nodes.stop);
    while node_share.symbols.at < node_share.symbols.stop { add_symbol(p, Symbol {}); }
    while node_share.extras.at < node_share.extras.stop { add_extra(p, NodeExtra {}); }
    for id in share.scopes.at..share.scopes.stop { c.scopes[id] = CheckScope { parent: -1, function_node: -1 }; }
    for id in share.roots.at..share.roots.stop { c.roots[id] = CheckRoot { value: -1, root: -1 }; }
    for id in share.effects.at..share.effects.stop { c.effects[id] = CheckEffect { function_node: -1, root: -1, kind: 0 }; }
    for id in share.returns.at..share.returns.stop { c.return_roots[id] = CheckReturnRoot { function_node: -1, index: -1, root: -1 }; }
    out[worker_id] = CheckBodyOut {
        nodes: node_share.nodes.blocks, symbols: node_share.symbols.blocks, extras: node_share.extras.blocks,
        scopes: share.scopes.blocks, roots: share.roots.blocks, effects: share.effects.blocks, returns: share.returns.blocks,
        failed: diagnostics.len > 0 || undecided || p.any_linear_type || node_share.full || c.component_symbols.len > 0 || c.linear_used,
        expansion_nodes: c.expansion_nodes, expansion_bindings: p.has_expansion_bindings,
    };
}
fn gp_body_spmd_range(ctx: const CheckBodyCtx&, out: CheckBodyOut[:], worker_id: i64, worker_count: i64) {
    if ctx.stage == 0 { check_stage_names(ctx, out, worker_id, worker_count); }
    else { check_stage_bodies(ctx, out, worker_id, worker_count); }
}
fn gp_body_spmd_dispatch(jobs: i64, ctx: const CheckBodyCtx&, out: CheckBodyOut[:]) -> bool {
    gp_body_spmd_range(ctx, out, 0, 1);
    return true;
}

struct CheckVisit { symbol: i64, part: i64 = 0, at: i64 = 0, other: i64 = -1, place: i64 = 0 }
// Sort the declared functions that the roots reach into units.
// A call looks at the parameters of every function with its name, also of those that need more arguments.
fn check_prepare_named(p: Program&, c: Checker&, ctx: const CheckBodyCtx&, name: i64) {
    var symbol: i64 = ctx.name_head[name];
    while symbol >= 0 {
        let node: i64 = p.symbols[symbol].node;
        if p.nodes[node].kind == N_FUNCTION && p.nodes[node].type_id < 0 {
            c.scope = p.symbols[symbol].scope; check_prepare_function(p, c, node); c.scope = 0;
        }
        symbol = ctx.name_next[symbol];
    }
}
fn check_plan_units(p: Program&, c: Checker&, plan: CheckPlan&, ctx: const CheckBodyCtx&, roots: const i64[:]) {
    let declarations = plan.declarations;
    var marks = CheckNameMarks {}; check_name_marks(marks, ctx.name_head.len);
    var reached: bool[>..] = []; reached.resize(declarations, false);
    // By symbol: a second range of names, for a body that was read later.
    var late: CheckNames[>..] = []; late.resize(declarations, CheckNames {}); var late_places: i32[>..] = [];
    var work: i64[>..] = []; var weight: i32[>..] = []; weight.resize(declarations, 0);
    for root in roots { if !reached[root] { reached[root] = true; work.push(root); } }
    var named: bool[>..] = []; named.resize(ctx.name_head.len, false);
    var scan = 0;
    while scan < work.len {
        let symbol = work[scan]; scan++;
        let node: i64 = p.symbols[symbol].node; let names = ctx.names[symbol];
        weight[symbol] = names.count;
        if node >= 0 && p.nodes[node].kind == N_FUNCTION {
            c.scope = p.symbols[symbol].scope; check_prepare_function(p, c, node); c.scope = 0;
            let before = p.tokens.len; parse_deferred_body(p, node);
            if p.tokens.len > before {
                let from = late_places.len;
                check_find_names(p, ctx, before, p.tokens.len, marks, symbol, late_places);
                late[symbol] = CheckNames { first: from as i32, count: (late_places.len - from) as i32 };
                weight[symbol] += (late_places.len - from) as i32;
            }
            if p.nodes[node].right >= 0 { check_function_syntax(p, c, node); }
        }
        for part in 0..2 {
            let list = if part == 0 { names } else { late[symbol] };
            let from = if part == 0 { ctx.starts[names.worker as i64] + names.first } else { list.first as i64 };
            for at in from..from + list.count {
                let place: i64 = if part == 0 { ctx.places[at] } else { late_places[at] };
                let name = place / CHECK_CODES;
                if !named[name] { named[name] = true; check_prepare_named(p, c, ctx, name); }
                var other = check_place_symbol(ctx, ctx.name_head[name], place);
                while other >= 0 {
                    if !reached[other] { reached[other] = true; work.push(other); }
                    other = check_place_symbol(ctx, ctx.name_next[other], place);
                }
            }
        }
    }
    // Tarjan's algorithm. A unit is complete after all that it reaches, so their order is the units'.
    var index: i32[>..] = []; index.resize(declarations, -1); var low: i32[>..] = []; low.resize(declarations, 0);
    var stack: i64[>..] = []; var visits: CheckVisit[>..] = []; var next = 0;
    plan.unit.resize(declarations, -1); plan.first.push(0);
    for root in roots {
        if index[root] >= 0 { continue; }
        index[root] = next as i32; low[root] = next as i32; next++; stack.push(root); visits.push(CheckVisit { symbol: root });
        while visits.len > 0 {
            let top = visits.len - 1; let v = visits[top]; let symbol = v.symbol;
            if v.other < 0 {
                let list = if v.part == 0 { ctx.names[symbol] } else { late[symbol] };
                if v.at < list.count {
                    let from = if v.part == 0 { ctx.starts[list.worker as i64] + list.first } else { list.first as i64 };
                    let place: i64 = if v.part == 0 { ctx.places[from + v.at] } else { late_places[from + v.at] };
                    visits[top].at++; visits[top].place = place; visits[top].other = check_place_symbol(ctx, ctx.name_head[place / CHECK_CODES], place); continue;
                }
                if v.part == 0 { visits[top].part = 1; visits[top].at = 0; continue; }
                visits.pop();
                if visits.len > 0 { let up = visits[visits.len - 1].symbol; low[up] = min(low[up], low[symbol]); }
                if low[symbol] == index[symbol] {
                    let unit = plan.first.len - 1;
                    // The one that is met first comes first.
                    var from = stack.len; loop { from--; if stack[from] == symbol { break; } }
                    for at in from..stack.len { plan.unit[stack[at]] = unit as i32; plan.members.push(stack[at] as i32); }
                    stack.resize(from);
                    plan.first.push(plan.members.len as i32);
                }
                continue;
            }
            let other = v.other; visits[top].other = check_place_symbol(ctx, ctx.name_next[other], v.place);
            if index[other] < 0 {
                index[other] = next as i32; low[other] = next as i32; next++; stack.push(other); visits.push(CheckVisit { symbol: other });
            } else if plan.unit[other] < 0 { low[symbol] = min(low[symbol], index[other]); }
        }
    }
    // Who waits for whom. A unit's work is what it and the units that wait for it need until the last is done.
    let units = plan.first.len - 1; plan.left = units;
    plan.waits.resize(units, 0); plan.rank.resize(units, 0); plan.user_first.resize(units + 1, 0);
    var seen: i32[>..] = []; seen.resize(units, -1); var edges: CheckUse[>..] = [];
    for unit in 0..units {
        for m in plan.first[unit] as i64..plan.first[unit + 1] as i64 {
            let symbol: i64 = plan.members[m];
            for part in 0..2 {
                let list = if part == 0 { ctx.names[symbol] } else { late[symbol] };
                let from = if part == 0 { ctx.starts[list.worker as i64] + list.first } else { list.first as i64 };
                for at in from..from + list.count {
                    let place: i64 = if part == 0 { ctx.places[at] } else { late_places[at] };
                    var other = check_place_symbol(ctx, ctx.name_head[place / CHECK_CODES], place);
                    while other >= 0 {
                        let to: i64 = plan.unit[other]; other = check_place_symbol(ctx, ctx.name_next[other], place);
                        if to == unit || seen[to] == unit { continue; }
                        seen[to] = unit as i32; edges.push(CheckUse { function: to as i32, symbol: unit as i32 });
                        plan.waits[unit] += 1; plan.user_first[to] += 1;
                    }
                }
            }
        }
    }
    var total = 0;
    for unit in 0..units + 1 { total += plan.user_first[unit]; plan.user_first[unit] = total as i32; }
    plan.users.resize(edges.len, 0);
    for e in edges { plan.user_first[e.function] -= 1; plan.users[plan.user_first[e.function]] = e.symbol; }
    var after: i64[>..] = []; after.resize(units, 0); var most = 0;
    var unit = units;
    while unit > 0 {
        unit--; var longest = 0; var own = 1;
        for at in plan.user_first[unit] as i64..plan.user_first[unit + 1] as i64 { longest = max(longest, after[plan.users[at]]); }
        for m in plan.first[unit] as i64..plan.first[unit + 1] as i64 { own += weight[plan.members[m]]; }
        after[unit] = own + longest; most = max(most, after[unit]); plan.work += own;
    }
    plan.longest = most;
    // Sort by it, the most first.
    var counts: i32[>..] = []; counts.resize(most + 2, 0);
    for a in after { counts[most - a + 1] += 1; }
    for i in 1..counts.len { counts[i] += counts[i - 1]; }
    plan.by_rank.resize(units, 0); plan.ready.resize((units + 63) / 64, 0);
    for a, u in after { let rank = counts[most - a]; counts[most - a] += 1; plan.rank[u] = rank; plan.by_rank[rank] = u as i32; }
    for u in 0..units { if plan.waits[u] == 0 { check_plan_ready(plan, u); } }
}

fn check_grow_shared(p: Program&, c: Checker&, ctx: const CheckBodyCtx&) {
    // The arrays that the threads add to must have their places in memory.
    share_grow_nodes(p, ctx.columns, p.nodes.len + 64 * SHARE_NODES);
    share_grow_symbols(p, ctx.columns, p.symbols.len + 64 * SHARE_SYMBOLS);
    share_grow_extras(p, p.node_extras.len + 64 * SHARE_EXTRAS);
    gp_grow_check_scopes(c.scopes, c.scopes.len * 3 + 64 * CHECK_SHARE_SCOPES);
    gp_grow_check_roots(c.roots, c.roots.len * 2 + 64 * CHECK_SHARE_ROOTS);
    gp_grow_check_effects(c.effects, c.effects.len * 2 + 64 * CHECK_SHARE_EFFECTS);
    gp_grow_check_returns(c.return_roots, c.return_roots.len * 2 + 64 * CHECK_SHARE_RETURNS);
}
fn check_cursor(start: i64, size: i64) -> ShareCursor { return ShareCursor { start: start, limit: CHECK_NO_LIMIT, size: size }; }
fn check_cursor_stop(c: const ShareCursor&, blocks: i64, workers: i64) -> i64 { return c.start + blocks * workers * c.size; }

// Check the functions that the program's roots reach on several threads. False
// when the threads met something that only a check by one thread can judge.
fn check_functions_shared(p: Program&, c: Checker&, declarations: i64, roots: const i64[:]) -> bool {
    let replay = c.records;
    let workers = min(p.jobs, 16);
    var plan = CheckPlan { declarations: declarations };
    var name_head: i32[>..] = []; name_head.resize(p.ident_count + 1, -1);
    var name_next: i32[>..] = []; name_next.resize(declarations, -1);
    var arity: i32[>..] = []; arity.resize(declarations, 255 << 8); var format_name = -1;
    for symbol in 0..declarations {
        let s: const Symbol& = p.symbols[symbol]; if s.node < 0 || s.name_token < 0 { continue; }
        let kind = p.nodes[s.node].kind;
        if kind != N_FUNCTION && kind != N_STRUCT && kind != N_ENUM && kind != N_ALIAS { continue; }
        let name = -token_ident_key(p, s.name_token); if name <= 0 { continue; }
        if name >= name_head.len { name_head.resize(name + 256, -1); }
        name_next[symbol] = name_head[name]; name_head[name] = symbol as i32;
        if kind == N_FUNCTION {
            if name <= p.idents.entries.len && p.idents.entries[name - 1].builtin == 2 { format_name = name; }
            var least: i64 = 0; var most: i64 = 0; var parameter: i64 = p.nodes[s.node].first;
            while parameter >= 0 { most++; if p.nodes[parameter].right < 0 { least = most; } parameter = p.nodes[parameter].next; }
            // More than a place can say.
            if most >= CHECK_ANY_CALL / 2 - 1 { most = 255; least = 0; }
            arity[symbol] = (least + (most << 8)) as i32;
        }
    }
    var names: CheckNames[>..] = []; names.resize(declarations, CheckNames {});
    var places: i32[>..] = [0]; var starts: i64[>..] = []; starts.resize(workers, 0);
    var columns = CheckColumns { root_nodes: c.root_nodes, variable_lookup: c.variable_lookup, root_symbols: c.root_symbols, link_scopes: c.link_scopes, name_hashes: c.name_hashes,
                                 fn_lists: c.fn_lists,
                                 token_copies: c.records.token_copies, reparse_body_tok: c.reparse_body_tok, reparse_body_node: c.reparse_body_node };
    var relied: i32[>..] = []; var exposed: i32[>..] = [];
    var ctx = CheckBodyCtx {
        relied: relied, exposed: exposed,
        program: p, base: c, stage: 0, plan: plan, name_head: name_head, name_next: name_next, arity: arity, format_name: format_name, names: names, places: places, starts: starts,
        nodes: check_cursor(0, 0), symbols: check_cursor(0, 0), extras: check_cursor(0, 0),
        scopes: check_cursor(0, 0), roots: check_cursor(0, 0), effects: check_cursor(0, 0), returns: check_cursor(0, 0),
        columns: columns, events: replay.events, warnings: replay.warnings, messages: replay.messages,
    };
    var out: CheckBodyOut[>..] = []; out.resize(workers, CheckBodyOut {});
    gp_body_spmd_dispatch(workers, ctx, out[..]);
    check_plan_units(p, c, plan, ctx, roots);
    if p.diagnostics.len > 0 { return false; }
    // Then the checks of this thread give the functions their places.
    if plan.longest * CHECK_WORTH_PARTS > plan.work * CHECK_WORTH { return true; }
    check_has_format_hooks(p, c);
    while c.format_symbol_scan < p.symbols.len {
        if token_is(p, p.symbols[c.format_symbol_scan].name_token, "format") { c.format_symbols.push(c.format_symbol_scan); }
        c.format_symbol_scan += 1;
    }
    // The tables by node and symbol get an entry for each that exists, and those without order room for more.
    let nodes = p.nodes.len; let symbols = p.symbols.len;
    c.root_nodes.resize(nodes, -1);
    while p.node_extra_direct.len < nodes { p.node_extra_direct.push(0); }
    c.variable_lookup.resize(symbols, -1); c.root_symbols.resize(symbols + ROOT_SYMBOL_SHIFT, -1);
    c.link_scopes.resize(symbols, -1); c.name_hashes.resize(symbols, 0); c.fn_lists.resize(symbols, CheckFnLists {});
    c.reparse_body_tok.resize(symbols, -1); c.reparse_body_node.resize(symbols, -1);
    if c.reparse_nodes.len == 0 { c.reparse_nodes.push(Node {}); }
    if c.reparse_extra_slots.len == 0 { c.reparse_extra_slots.push(0); }
    if c.reparse_extra_direct.len == 0 { c.reparse_extra_direct.push(0); }
    if c.reparse_extras.len == 0 { c.reparse_extras.push(NodeExtra {}); }
    type_index_sync(p); let types = p.types.len; let room = types + 16384;
    while p.type_properties.len < room * 8 { p.type_properties.push(0); }
    while p.enum_fixed_cache.len < nodes { p.enum_fixed_cache.push(0); }
    while p.builtin_symbols.len < 128 { p.builtin_symbols.push(-1); }
    var buckets: i64 = 1024; while buckets < 4 * room { buckets <<= 1; }
    p.type_buckets.clear(); p.type_buckets.resize(buckets, TypeBucket {});
    for id in 0..types { type_link(p, id); }
    var spec_room: i64 = 4096; while spec_room < 4 * (c.specializations.len + declarations) { spec_room <<= 1; }
    check_reserve_specializations(c, spec_room);
    var name_room: i64 = 1024; while name_room < 4 * c.linked.len { name_room <<= 1; }
    c.name_table.clear(); c.name_table.resize(name_room, -1);
    for old in c.linked {
        let bucket = check_name_bucket(c, c.name_hashes[old], c.link_scopes[old]);
        p.symbols[old].name_next = c.name_table[bucket]; c.name_table[bucket] = old;
    }
    var extra_room: i64 = 16384; while extra_room < 4 * p.node_extra_neg { extra_room <<= 1; }
    if p.node_extra_slots.len < extra_room { node_extra_slots_grow(p, extra_room); }
    columns.extra_neg = p.node_extra_neg;
    if c.operation_functions.len == 0 { c.operation_functions.push(0); }
    ctx.nodes = check_cursor(nodes, SHARE_NODES); ctx.symbols = check_cursor(symbols, SHARE_SYMBOLS);
    ctx.extras = check_cursor(p.node_extras.len, SHARE_EXTRAS); ctx.scopes = check_cursor(c.scopes.len, CHECK_SHARE_SCOPES);
    ctx.roots = check_cursor(c.roots.len, CHECK_SHARE_ROOTS); ctx.effects = check_cursor(c.effects.len, CHECK_SHARE_EFFECTS);
    ctx.returns = check_cursor(c.return_roots.len, CHECK_SHARE_RETURNS);
    replay.first_scope = c.scopes.len; replay.first_symbol = symbols; replay.workers = workers;
    check_grow_shared(p, c, ctx);
    relied.resize(c.variables.len, -1); exposed.resize(c.variables.len, -1);
    ctx.stage = 1;
    gp_body_spmd_dispatch(workers, ctx, out[..]);
    var most = CheckBodyOut {};
    for w in out {
        most.nodes = max(most.nodes, w.nodes); most.symbols = max(most.symbols, w.symbols); most.extras = max(most.extras, w.extras);
        most.scopes = max(most.scopes, w.scopes); most.roots = max(most.roots, w.roots); most.effects = max(most.effects, w.effects);
        most.returns = max(most.returns, w.returns);
        if w.failed { plan.failed = true; }
        c.expansion_nodes += w.expansion_nodes;
        p.has_expansion_bindings = p.has_expansion_bindings || w.expansion_bindings;
    }
    for &v, at in c.variables {
        if relied[at] >= 0 && exposed[at] >= 0 { plan.failed = true; }
        if relied[at] >= 0 && v.literal_use < 0 { v.literal_use = relied[at]; }
        if exposed[at] >= 0 && v.writable_use < 0 { v.writable_use = exposed[at]; }
    }
    if plan.failed || c.expansion_nodes > p.expansion_limit { return false; }
    let symbol_stop = check_cursor_stop(ctx.symbols, most.symbols, workers); let node_stop = check_cursor_stop(ctx.nodes, most.nodes, workers);
    let extra_stop = check_cursor_stop(ctx.extras, most.extras, workers); let scope_stop = check_cursor_stop(ctx.scopes, most.scopes, workers);
    let root_stop = check_cursor_stop(ctx.roots, most.roots, workers); let effect_stop = check_cursor_stop(ctx.effects, most.effects, workers);
    let return_stop = check_cursor_stop(ctx.returns, most.returns, workers);
    share_grow_nodes(p, ctx.columns, node_stop); share_grow_symbols(p, ctx.columns, symbol_stop); share_grow_extras(p, extra_stop);
    gp_grow_check_scopes(c.scopes, scope_stop); gp_grow_check_roots(c.roots, root_stop);
    gp_grow_check_effects(c.effects, effect_stop); gp_grow_check_returns(c.return_roots, return_stop);
    // Blocks that some threads didn't need.
    for w, worker in out {
        for round in w.nodes..most.nodes {
            let first = nodes + (round * workers + worker) * SHARE_NODES;
            for id in first..first + SHARE_NODES { p.nodes[id] = Node {}; p.node_extra_direct[id] = 0; c.root_nodes[id] = -1; }
        }
        for round in w.symbols..most.symbols {
            let first = symbols + (round * workers + worker) * SHARE_SYMBOLS;
            for id in first..first + SHARE_SYMBOLS {
                p.symbols[id] = Symbol {}; c.root_symbols[id + ROOT_SYMBOL_SHIFT] = -1; c.link_scopes[id] = -1; c.fn_lists[id] = CheckFnLists {};
                c.reparse_body_tok[id] = -1; c.reparse_body_node[id] = -1;
            }
        }
        for round in w.extras..most.extras {
            let first = ctx.extras.start + (round * workers + worker) * SHARE_EXTRAS;
            for id in first..first + SHARE_EXTRAS { p.node_extras[id] = NodeExtra {}; }
        }
        for round in w.scopes..most.scopes {
            let first = ctx.scopes.start + (round * workers + worker) * CHECK_SHARE_SCOPES;
            for id in first..first + CHECK_SHARE_SCOPES { c.scopes[id] = CheckScope { parent: -1, function_node: -1 }; }
        }
        for round in w.roots..most.roots {
            let first = ctx.roots.start + (round * workers + worker) * CHECK_SHARE_ROOTS;
            for id in first..first + CHECK_SHARE_ROOTS { c.roots[id] = CheckRoot { value: -1, root: -1 }; }
        }
        for round in w.effects..most.effects {
            let first = ctx.effects.start + (round * workers + worker) * CHECK_SHARE_EFFECTS;
            for id in first..first + CHECK_SHARE_EFFECTS { c.effects[id] = CheckEffect { function_node: -1, root: -1, kind: 0 }; }
        }
        for round in w.returns..most.returns {
            let first = ctx.returns.start + (round * workers + worker) * CHECK_SHARE_RETURNS;
            for id in first..first + CHECK_SHARE_RETURNS { c.return_roots[id] = CheckReturnRoot { function_node: -1, index: -1, root: -1 }; }
        }
    }
    p.nodes.resize(node_stop); p.node_extra_direct.resize(node_stop); c.root_nodes.resize(node_stop);
    p.symbols.resize(symbol_stop); p.node_extras.resize(extra_stop);
    c.variable_lookup.resize(symbols); c.root_symbols.resize(symbol_stop + ROOT_SYMBOL_SHIFT); c.link_scopes.resize(symbol_stop); c.name_hashes.resize(symbol_stop);
    c.fn_lists.resize(symbol_stop);
    c.reparse_body_tok.resize(symbol_stop); c.reparse_body_node.resize(symbol_stop);
    c.scopes.resize(scope_stop); c.roots.resize(root_stop);
    c.effects.resize(effect_stop); c.return_roots.resize(return_stop);
    replay.last_scope = c.scopes.len;
    p.type_indexed = p.types.len;
    p.node_extra_neg = columns.extra_neg;
    c.spec_originals_used = c.specializations.len;
    // The variables of the threads are gone, and with them what their functions captured.
    for id in 0..c.fn_lists.len { c.fn_lists[id].env_head = -1; }
    // Each function's records, in the order of its check.
    replay.heads.resize(symbol_stop, -1); replay.ordered.resize(symbol_stop, false); replay.active.resize(symbol_stop, false); replay.entered.resize(symbol_stop, false);
    replay.own_token.resize(symbol_stop, -1);
    for i in 0..replay.owned.len / 2 { replay.own_token[replay.owned[2 * i]] = replay.owned[2 * i + 1]; }
    var at = replay.events.len;
    while at > 0 {
        at--; let symbol = p.nodes[replay.events[at].function].symbol;
        replay.events[at].next = replay.heads[symbol]; replay.heads[symbol] = at as i32;
    }
    return true;
}

let CHECK_SHARE_NODES: i64 = 32768;
// One function that needs most of the work, or a circle of them, leaves too little for other threads.
let CHECK_WORTH: i64 = 35; let CHECK_WORTH_PARTS: i64 = 100;
fn check_threads_allowed(p: Program&, c: Checker&) -> bool {
    if p.check_restart || p.jobs < 2 || p.nodes.len < CHECK_SHARE_NODES || p.share != null || p.diagnostics.len > 0 { return false; }
    if watch_active || watch_chk_rec_active || c.watch_inplace_target >= 0 { return false; }
    if c.any_coro_fn || p.coro.decls.len > 0 || c.linear_used || p.any_linear_type || c.optional_globals { return false; }
    if c.component_symbols.len > 0 { return false; }
    if p.record_cache_deps || p.dump_ir || p.c_target || p.wasm_debug_map { return false; }
    for t in p.types { if t.kind == TY_ARRAY && t.element < 0 { return false; } }
    return true;
}
// The functions that the program starts with, by symbol.
fn check_program_roots(p: Program&, declarations: i64, roots: i64[>..]&) {
    for i in 0..declarations {
        let s = p.symbols[i]; if s.node < 0 || p.nodes[s.node].kind != N_FUNCTION { continue; }
        let flags = p.nodes[s.node].flags;
        if (flags & F_GENERIC) != 0 && (flags & F_EXPORT) == 0 { continue; }
        if (flags & (F_EXPORT | F_THREAD)) != 0 || p.library && !p.reachable_program || s.scope == 0 && token_is(p, s.name_token, "main") { roots.push(i); }
    }
}
