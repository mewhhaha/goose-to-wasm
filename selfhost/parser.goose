import model;
import lexer;
import expansion_bind;

// Cursors and table IDs survive recursion and table growth; borrowed elements do not.
struct ParseCursor {
    source: i64, at: i64, end: i64, tokens: const Token[:], kind: u8 = 0,
    no_record: bool = false, statement: bool = false, ended: bool = false,
    for_binding: bool = false,
    namespace_token: i64 = -1, file_namespace: i64 = -1,
    root: i64 = -1, has_ns_alias: bool = false,
    declaration_seen: bool = false, function: i64 = -1,
    tentative: bool = false, failed: bool = false,
    has_expansion: bool = false, defer_bodies: bool = false,
    // Inside a `const if` condition, where has_default< and same< begin queries.
    const_condition: bool = false,
    // §7.16 coroutine parsing context: in_coro > 0 inside a coro fn body (and
    // nested functions inside it); yield_value stops `as` casts after yield.
    in_coro: i64 = 0, yield_value: bool = false,
}
inline fn parse_kind(c: ParseCursor&) -> i64 {
    return c.kind;
}
inline fn parse_refresh(c: ParseCursor&) {
    let end = c.end;
    let tokens = c.tokens;
    var at = c.at;
    var kind = T_EOF as u8;
    if at < end {
        kind = tokens[at].kind;
        while kind == T_INVALID && at + 1 < end {
            at++;
            kind = tokens[at].kind;
        }
    }
    c.at = at;
    c.kind = kind;
}
inline fn parse_ahead(c: ParseCursor&, ahead: i64 = 1) -> i64 {
    if c.at + ahead >= c.end { return T_EOF; }
    return c.tokens[c.at + ahead].kind;
}
inline fn parse_next(c: ParseCursor&) -> i64 {
    let token = c.at;
    let next = token + 1;
    if next < c.end {
        c.at = next;
        c.kind = c.tokens[next].kind;
        if c.kind == T_INVALID { parse_refresh(c); }
    } else { parse_refresh(c); }
    return token;
}
inline fn parse_accept(c: ParseCursor&, kind: i64) -> bool {
    if parse_kind(c) != kind { return false; }
    parse_next(c); return true;
}
inline fn parse_at_fatal_eof(c: ParseCursor&) -> bool {
    return c.at < c.end && c.tokens[c.at].kind == T_EOF && (c.tokens[c.at].flags & 1) != 0;
}
fn parse_error(p: Program&, c: ParseCursor&, message: const u8[:]) {
    c.failed = true;
    if !c.tentative && !parse_at_fatal_eof(c) { diagnose(p, c.at, message); }
}
inline fn parse_expect(p: Program&, c: ParseCursor&, kind: i64, message: const u8[:]) -> i64 {
    let token = c.at;
    if !parse_accept(c, kind) { parse_error(p, c, message); }
    return token;
}
fn parse_expect_close_fail(p: Program&, c: ParseCursor&, open_token: i64, message: const u8[:]) {
    c.failed = true;
    if !c.tentative && !parse_at_fatal_eof(c) {
        if open_token >= 0 && open_token < p.tokens.len && open_token != c.at {
            var full: u8[>..] = [];
            full.append(message);
            full.append("\n  note: opening delimiter at ");
            format_token_location(p, open_token, full);
            diagnose(p, c.at, full);
        } else {
            diagnose(p, c.at, message);
        }
    }
}
inline fn parse_expect_close(p: Program&, c: ParseCursor&, kind: i64, open_token: i64, message: const u8[:]) -> i64 {
    let token = c.at;
    if !parse_accept(c, kind) { parse_expect_close_fail(p, c, open_token, message); }
    return token;
}
inline fn parse_node(p: Program&, kind: i64, token: i64) -> i64 {
    let id = p.nodes.len;
    p.nodes.push(Node { kind: kind as i32, token: token as i32 });
    return id;
}
inline fn parse_append_node(p: Program&, node: Node) -> i64 {
    let id = p.nodes.len;
    p.nodes.push(node);
    return id;
}
// Abandoned tentative nodes become unlinked empty nodes. The table never shrinks,
// so checker-held node values stay valid when a deferred body is parsed.
fn parse_rewind(p: Program&, count: i64) {
    for i in count..p.nodes.len { p.nodes[i] = Node { kind: N_EMPTY }; }
}
inline fn parse_link(p: Program&, first: i64&, last: i64&, node: i64) {
    if node < 0 { return; }
    if first < 0 { first = node; } else { p.nodes[last].next = node as i32; }
    last = node;
}
inline fn parse_ctx(c: ParseCursor&, tag: u8) -> bool {
    return parse_kind(c) == T_IDENT && (c.tokens[c.at].flags & 0x7f) == tag;
}
fn parse_word(p: Program&, c: ParseCursor&, word: const u8[:]) -> bool {
    return parse_kind(c) == T_IDENT && token_is(p, c.at, word);
}
inline fn parse_from(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_FROM) { return false; }
    let next = parse_ahead(c);
    return next == T_IDENT || next == T_COLONCOLON;
}
inline fn parse_coro(c: ParseCursor&) -> bool {
    return parse_ctx(c, CTX_CORO) && parse_ahead(c) == T_FN;
}
inline fn parse_inline(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_INLINE) { return false; }
    let next = parse_ahead(c);
    return next == T_FN || next == T_RECURSIVE || next == T_THREADFN || (next == T_IDENT && (c.tokens[c.at + 1].flags & 0x7f) == CTX_CORO);
}
inline fn parse_checkfree(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_CHECKFREE) { return false; }
    let next = parse_ahead(c);
    return next == T_FN || next == T_RECURSIVE || next == T_THREADFN || next == T_SIMD || next == T_EXTERN || next == T_IDENT;
}
fn parse_trusted(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_TRUSTED) { return false; }
    let next = parse_ahead(c);
    if next == T_FN || next == T_RECURSIVE || next == T_THREADFN || next == T_SIMD || next == T_EXTERN || next == T_EXPORT { return true; }
    let fl1 = c.tokens[c.at + 1].flags & 0x7f;
    return next == T_IDENT && fl1 >= CTX_INLINE && fl1 <= CTX_CORO;
}
inline fn parse_linear_qual(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_LINEAR) { return false; }
    let next = parse_ahead(c);
    return next == T_IDENT || next == T_CONST || next == T_COLONCOLON || (next >= T_TBOOL && next <= T_TF64);
}
fn parse_deprecated(c: ParseCursor&) -> bool {
    if !parse_ctx(c, CTX_DEPRECATED) { return false; }
    var at = c.at + 1;
    while at < c.end && c.tokens[at].kind == T_INVALID { at++; }
    if at < c.end && c.tokens[at].kind == T_STRLIT {
        at++;
        while at < c.end && c.tokens[at].kind == T_INVALID { at++; }
    }
    if at >= c.end { return false; }
    let kind = c.tokens[at].kind;
    if kind == T_FN || kind == T_RECURSIVE || kind == T_THREADFN || kind == T_SIMD || kind == T_EXTERN || kind == T_EXPORT { return true; }
    let fl = c.tokens[at].flags & 0x7f;
    return kind == T_IDENT && (fl == CTX_INLINE || fl == CTX_CHECKFREE || fl == CTX_TRUSTED || fl == CTX_CORO);
}
fn parse_find_ns_alias(p: Program&, c: ParseCursor&, token: i64) -> i64 {
    if !c.has_ns_alias || c.root < 0 { return -1; }
    var child = p.nodes[c.root].first;
    while child >= 0 {
        let n = p.nodes[child];
        if n.kind == N_NAMESPACE && (n.flags & F_REFERENCE) != 0 && same_name(p, n.token, token) {
            return n.scope;
        }
        child = n.next;
    }
    return -1;
}
recursive fn parse_diag_ns_alias(p: Program&, c: ParseCursor&, prefix: const u8[:], token: i64, target: i64) {
    var msg: u8[>..] = [];
    msg.append(prefix);
    msg.append(token_text(p, token));
    msg.append(" is an alias of ");
    msg.append(token_text(p, target));
    parse_error(p, c, msg);
}
recursive fn parse_diag_dup_decl(p: Program&, token: i64, prev: i64) {
    var msg: u8[>..] = [];
    msg.append("duplicate declaration name: `"); msg.append(token_text(p, token)); msg.push('`');
    if prev >= 0 && prev < p.tokens.len {
        msg.append("\n  note: previously declared at ");
        format_token_location(p, prev, msg);
    }
    diagnose(p, token, msg);
}
fn parse_qualified(p: Program&, c: ParseCursor&, declaration: bool = false) -> i64 {
    let start = c.at;
    let absolute = parse_accept(c, T_COLONCOLON);
    var token = if parse_kind(c) == T_IDENT { parse_next(c) }
                else { parse_expect(p, c, T_IDENT, "expected identifier") };
    if !absolute && parse_accept(c, T_COLONCOLON) {
        if declaration {
            let target = parse_find_ns_alias(p, c, token);
            if target >= 0 {
                parse_diag_ns_alias(p, c, "a declaration names its namespace, not an alias: ", token, target);
            }
            c.namespace_token = token;
        }
        token = parse_expect(p, c, T_IDENT, "expected identifier after ::");
    } else if absolute && declaration { c.namespace_token = -1; }
    return parse_append_node(p, Node {
        integer: start, kind: N_NAME, token: token as i32,
        scope: c.namespace_token as i32, aux: (c.at - start) as i32,
    });
}
// The storage a relative reference or index type names: a global, or a
// field path of one (`nodes.items`, upstream ParseStorageName), each field a
// member node over the path before it.
fn parse_storage_name(p: Program&, c: ParseCursor&) -> i64 {
    var id = parse_qualified(p, c);
    while parse_kind(c) == T_DOT && parse_ahead(c) == T_IDENT {
        parse_next(c);
        let member = parse_node(p, N_MEMBER, parse_next(c)); p.nodes[member].left = id as i32; id = member;
    }
    return id;
}
fn parse_angle_end(p: Program&, c: ParseCursor&) {
    if parse_accept(c, T_GT) { return; }
    // Consume the first half of >> here. Leave the token intact for
    // tentative parsing and expose the second > through the cursor.
    if parse_kind(c) == T_SHR { c.kind = T_GT as u8; return; }
    parse_error(p, c, "expected > to close type argument list");
}
inline fn parse_duplicate(p: Program&, c: ParseCursor&, first: i64, token: i64) {
    if first < 0 { return; }
    parse_duplicate_walk(p, c, first, token);
}
fn parse_duplicate_walk(p: Program&, c: ParseCursor&, first: i64, token: i64) {
    var id = first;
    while id >= 0 {
        if same_name(p, p.nodes[id].token, token) {
            c.failed = true;
            if !c.tentative {
                parse_diag_dup_decl(p, token, p.nodes[id].token);
            }
            return;
        }
        id = p.nodes[id].next;
    }
}
fn parse_resync(p: Program&, c: ParseCursor&, declaration: bool) {
    var braces = 0;
    loop {
        let kind = parse_kind(c);
        if kind == T_EOF { return; }
        if kind == T_RCURLY && braces == 0 { if declaration { parse_next(c); } return; }
        parse_next(c);
        if kind == T_LCURLY { braces++; }
        if kind == T_RCURLY { braces--; if declaration && braces == 0 { return; } }
        if kind == T_SEMI && braces == 0 { return; }
    }
}
// A cast (`as`) converts to a number, an index type or a bound type, never to
// a variable-mode ADT: the `..` after its type is the range or slice operator.
recursive fn parse_type(p: Program&, c: ParseCursor&, cast: bool = false) -> i64 {
    let token = c.at;
    var linear_q = parse_linear_qual(c);
    if linear_q { parse_next(c); }
    var constant = parse_accept(c, T_CONST);
    var id: i64 = -1;
    let kind = parse_kind(c);
    if kind == T_LPAREN {
        let open = parse_next(c);
        let saved = c.for_binding; c.for_binding = false;
        id = parse_type(p, c); c.for_binding = saved;
        parse_expect_close(p, c, T_RPAREN, open, "expected ) after type");
    } else if kind == T_FN {
        parse_next(c);
        id = parse_node(p, N_TYPE_FN, token);
        if parse_kind(c) == T_LPAREN {
            let open = parse_next(c);
            p.nodes[id].flags |= F_EXPLICIT_PARAMS;
            let args = parse_type_list(p, c, T_RPAREN);
            p.nodes[id].first = args as i32;
            parse_expect_close(p, c, T_RPAREN, open, "expected ) after function argument types");
            if parse_accept(c, T_ARROW) {
                var results: i64 = -1;
                if parse_kind(c) == T_LPAREN {
                    let ropen = parse_next(c);
                    results = parse_type_list(p, c, T_RPAREN);
                    parse_expect_close(p, c, T_RPAREN, ropen, "expected ) after function result types");
                } else { results = parse_type(p, c); }
                p.nodes[id].left = results as i32;
            }
        }
    } else if kind == T_IDENT || kind == T_COLONCOLON {
        id = parse_qualified(p, c);
        p.nodes[id].kind = N_TYPE_NAME;
        if parse_accept(c, T_LT) {
            let arguments = parse_type_list(p, c, T_GT);
            p.nodes[id].first = arguments as i32;
            parse_angle_end(p, c);
        }
    } else if kind >= T_TBOOL && kind <= T_TF64 {
        id = parse_node(p, N_TYPE_NAME, parse_next(c));
        if !c.for_binding && (parse_kind(c) == T_IN || parse_ctx(c, CTX_UPTO)) {
            let upto = parse_ctx(c, CTX_UPTO); parse_next(c);
            if kind < T_TU8 || kind > T_TU64 { parse_error(p, c, "an index type requires u8, u16, u32 or u64"); }
            let bound = parse_storage_name(p, c); p.nodes[id].third = bound as i32;
            p.nodes[id].flags |= F_INDEX_TYPE;
            if upto { p.nodes[id].flags |= F_BOUND_TYPE; }
            let postfix = parse_kind(c);
            if postfix == T_LBRACKET || postfix == T_BITAND || postfix == T_QUESTION || postfix == T_DOTDOT && !cast || postfix == T_DOT {
                parse_error(p, c, "an index type takes no postfix; parenthesize the index type");
            }
            if constant { p.nodes[id].flags |= TF_CONST; }
            if linear_q { p.nodes[id].flags |= F_LINEAR; }
            return id;
        }
    } else {
        parse_error(p, c, "expected a type");
        return parse_node(p, N_EMPTY, parse_next(c));
    }
    loop {
        let postfix = parse_kind(c);
        if postfix == T_LBRACKET {
            let at = parse_next(c);
            let array = parse_node(p, N_TYPE_ARRAY, at);
            p.nodes[array].left = id as i32;
            if parse_accept(c, T_COLON) {
                p.nodes[array].integer = A_SLICE;
                if constant { p.nodes[array].flags |= TF_CONST; constant = false; }
                if linear_q { p.nodes[array].flags |= F_LINEAR; linear_q = false; }
            } else if parse_kind(c) == T_RBRACKET { p.nodes[array].integer = A_VAR; }
            else if parse_accept(c, T_GT) {
                parse_expect(p, c, T_DOTDOT, "expected .. in growable array type");
                p.nodes[array].integer = A_GROW;
                if parse_accept(c, T_LT) { p.nodes[array].integer = A_GROWSHRINK; }
            } else if parse_accept(c, T_DOTDOT) {
                p.nodes[array].integer = A_LIMITED;
                if parse_kind(c) != T_RBRACKET {
                    let size = parse_subexpr(p, c, false); p.nodes[array].right = size as i32;
                }
            } else if parse_kind(c) >= T_TBOOL && parse_kind(c) <= T_TF64 {
                let storage_kind = parse_kind(c);
                if storage_kind != T_TVARINT && (storage_kind < T_TU8 || storage_kind > T_TU64) {
                    parse_error(p, c, "array length storage requires an unsigned integer or varint");
                }
                let storage = parse_node(p, N_TYPE_NAME, parse_next(c));
                p.nodes[array].third = storage as i32; p.nodes[array].integer = A_VAR;
            } else {
                let size = parse_subexpr(p, c, false); p.nodes[array].right = size as i32;
                p.nodes[array].integer = A_FIXED;
            }
            parse_expect_close(p, c, T_RBRACKET, at, "expected ] after array type"); id = array;
        } else if postfix == T_BITAND || postfix == T_QUESTION {
            let at = parse_next(c);
            if postfix == T_QUESTION && p.nodes[id].kind == N_TYPE_REF {
                if (p.nodes[id].flags & TF_OPTIONAL) != 0 { parse_error(p, c, "type is already optional"); }
                p.nodes[id].flags |= TF_OPTIONAL;
            } else {
                let reference = parse_node(p, N_TYPE_REF, at); p.nodes[reference].left = id as i32;
                if constant { p.nodes[reference].flags |= TF_CONST; constant = false; }
                if linear_q { p.nodes[reference].flags |= F_LINEAR; linear_q = false; }
                if postfix == T_QUESTION { p.nodes[reference].flags |= TF_OPTIONAL; }
                if postfix == T_BITAND && parse_accept(c, T_LT) {
                    let storage_kind = parse_kind(c);
                    if storage_kind != T_TVARINT && (storage_kind < T_TU8 || storage_kind > T_TU64) {
                        parse_error(p, c, "relative reference width requires an unsigned integer or varint");
                    }
                    let storage = parse_node(p, N_TYPE_NAME, parse_next(c)); p.nodes[reference].right = storage as i32;
                    if parse_accept(c, T_IN) {
                        let pool = parse_storage_name(p, c); p.nodes[reference].third = pool as i32;
                    }
                    parse_angle_end(p, c);
                }
                id = reference;
            }
        } else if postfix == T_DOTDOT && !cast {
            parse_next(c);
            if p.nodes[id].kind != N_TYPE_NAME { parse_error(p, c, "variable mode applies only to ADT type names"); }
            if (p.nodes[id].flags & F_VARIABLE_MODE) != 0 { parse_error(p, c, "type is already variable-mode"); }
            p.nodes[id].flags |= F_VARIABLE_MODE;
        } else if postfix == T_DOT {
            parse_next(c);
            let variant = parse_node(p, N_TYPE_NAME, parse_expect(p, c, T_IDENT, "expected variant type name"));
            p.nodes[variant].left = id as i32; id = variant;
        } else { break; }
    }
    if constant { p.nodes[id].flags |= TF_CONST; }
    if linear_q { p.nodes[id].flags |= F_LINEAR; }
    return id;
}
recursive fn parse_type_list(p: Program&, c: ParseCursor&, closing: i64) -> i64 {
    var first: i64 = -1; var last: i64 = -1;
    while parse_kind(c) != closing && parse_kind(c) != T_EOF && !(closing == T_GT && parse_kind(c) == T_SHR) {
        let at = c.at; let before = c.kind;
        let item = parse_type(p, c); parse_link(p, first, last, item);
        if at == c.at && before == c.kind { parse_error(p, c, "type list made no progress"); break; }
        if !parse_accept(c, T_COMMA) { break; }
    }
    return first;
}
// Indexed by token kind through T_AS. A zero ends this expression.
// Binary operators have precedence 1..10. Postfix operators bind even
// inside a unary operand.
let PARSE_POSTFIX: i64 = 11;
let PARSE_PRECEDENCE: u8[T_AS + 1] = [
    0, 0, 0, 0, 0, 11, 0, 11, 0, 0, 0, 0, 0, 0, 0, 0,
    11, 0, 0, 3, 3, 9, 9, 10, 10, 10, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 3, 3, 4, 4, 4, 4, 8, 8, 0, 0, 0,
    0, 7, 5, 6, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 11,
];
recursive fn parse_subexpr(p: Program&, c: ParseCursor&, restricted: bool) -> i64 {
    let no_record = c.no_record; let statement = c.statement; let ended = c.ended; let yv = c.yield_value;
    c.no_record = restricted; c.statement = false; c.ended = false; c.yield_value = false;
    let id = parse_expr(p, c);
    c.no_record = no_record; c.statement = statement; c.ended = ended; c.yield_value = yv;
    return id;
}
inline fn parse_simple_name(p: Program&, c: ParseCursor&, token: i64) -> i64 {
    return parse_append_node(p, Node {
        integer: token, kind: N_NAME, token: token as i32,
        scope: c.namespace_token as i32, aux: 1,
    });
}
// At the start of an expression control forms can stand alone. For a
let PARSE_TYPE_FOLLOW_MASK: u64 =
    ((1 as u64) << T_LBRACKET) | ((1 as u64) << T_COMMA) | ((1 as u64) << T_QUESTION) |
    ((1 as u64) << T_COLONCOLON) | ((1 as u64) << T_DOT) | ((1 as u64) << T_DOTDOT) |
    ((1 as u64) << T_LT) | ((1 as u64) << T_GT) | ((1 as u64) << T_SHR) | ((1 as u64) << T_BITAND);

inline fn parse_can_start_type_args(c: const ParseCursor&, lt_at: i64, call_only: bool) -> bool {
    let n = c.end;
    let i1 = lt_at + 1;
    if i1 >= n { return false; }
    let t1 = c.tokens[i1].kind as i64;
    if t1 == T_IDENT {
        if (c.tokens[i1].flags & 0x7f) == CTX_LINEAR { return true; }
        let i2 = lt_at + 2;
        if i2 >= n { return false; }
        let t2 = c.tokens[i2].kind as i64;
        if t2 >= 64 || ((PARSE_TYPE_FOLLOW_MASK >> (t2 as u64)) & 1) == 0 { return false; }
        if t2 == T_GT {
            let i3 = lt_at + 3;
            if i3 >= n { return false; }
            let t3 = c.tokens[i3].kind as i64;
            if call_only { return t3 == T_LPAREN; }
            return t3 == T_LPAREN || (t3 == T_LCURLY && !c.no_record) || t3 == T_DOT;
        }
        return true;
    }
    return (t1 >= T_TBOOL && t1 <= T_TF64) || t1 == T_CONST || t1 == T_LPAREN || t1 == T_COLONCOLON || t1 == T_FN;
}

// binary right operand start above the operator so ties associate left.
recursive fn parse_expr(p: Program&, c: ParseCursor&, minimum: i64 = 0) -> i64 {
    let prefix = parse_kind(c);
    if minimum == 0 {
        if c.in_coro > 0 && prefix == T_IDENT && (c.tokens[c.at].flags & 0x7f) == CTX_YIELD { return parse_yield(p, c); }
        if (prefix == T_LCURLY || prefix >= T_IF) && (prefix < T_TRUE || prefix > T_SELF) {
            return parse_control(p, c);
        }
    }
    // A recursive operand consumes its own trailing postfix operators.
    // Once we form a unary or binary expression, only infix operators
    // can follow at this depth.
    var left: i64 = -1; var postfix = true;
    // Ordinary names need a single lookahead. Leave qualification, type
    // arguments, records and invalid-token recovery to parse_primary.
    if prefix == T_IDENT && c.in_coro == 0 && c.at + 1 < c.end {
        let at = c.at; let ahead = c.tokens[at + 1].kind;
        if ahead != T_COLONCOLON && ahead != T_INVALID && ahead != T_LCURLY &&
           (ahead != T_LT || (!c.const_condition && !parse_can_start_type_args(c, at + 1, false))) {
            c.at = at + 1; c.kind = ahead;
            left = parse_simple_name(p, c, at);
        } else { left = parse_primary(p, c); }
    } else if prefix == T_INTLIT {
        let at = parse_next(c);
        let tok: const Token& = c.tokens[at];
        left = parse_append_node(p, Node {
            integer: tok.integer, flags: if (tok.flags & 1) != 0 { F_UNSIGNED } else { 0 },
            kind: N_INTEGER, token: at as i32, scope: c.namespace_token as i32,
        });
    } else if prefix == T_MINUS || prefix == T_NOT || prefix == T_BITNOT || prefix == T_BITAND {
        let token = parse_next(c);
        let statement = c.statement; let ended = c.ended;
        c.statement = false; c.ended = false;
        let operand = parse_expr(p, c, PARSE_POSTFIX); postfix = false;
        c.statement = statement; c.ended = ended;
        left = parse_append_node(p, Node {
            integer: prefix, kind: N_UNARY, token: token as i32, left: operand as i32,
        });
    } else { left = parse_primary(p, c); }
    loop {
        if c.ended { return left; }
        let kind = parse_kind(c);
        if kind > T_AS { return left; }
        let precedence: i64 = PARSE_PRECEDENCE[kind];
        if precedence == 0 || precedence < minimum { return left; }
        if precedence == PARSE_POSTFIX {
            if !postfix { return left; }
            if kind == T_LPAREN { left = parse_call(p, c, left); }
            else if kind == T_LBRACKET {
                let token = parse_next(c); var low: i64 = -1; var high: i64 = -1; var flags: i64 = 0;
                if parse_kind(c) != T_DOTDOT {
                    if parse_accept(c, T_XOR) { flags |= F_FROM_END; }
                    low = parse_subexpr(p, c, false);
                }
                var node_kind = N_INDEX;
                if parse_accept(c, T_DOTDOT) {
                    node_kind = N_SLICE;
                    if parse_kind(c) != T_RBRACKET {
                        if parse_accept(c, T_XOR) { flags |= F_TO_END; }
                        high = parse_subexpr(p, c, false);
                    }
                } else if flags != 0 { parse_error(p, c, "^ bounds are only valid in slices"); }
                parse_expect_close(p, c, T_RBRACKET, token, "expected ] after index or slice");
                left = parse_append_node(p, Node {
                    flags: flags, kind: node_kind, token: token as i32,
                    left: left as i32, right: low as i32, third: high as i32,
                });
            } else if kind == T_DOT {
                parse_next(c);
                let token = parse_expect(p, c, T_IDENT, "expected field or variant name");
                let id = parse_append_node(p, Node {
                    kind: N_MEMBER, token: token as i32, left: left as i32,
                    scope: c.namespace_token as i32,
                });
                // x.f<T>(a) calls f<T>(x, a), by the rule f<T>( follows; else a comparison.
                var arguments: i64 = -1;
                if parse_kind(c) == T_LT && parse_can_start_type_args(c, c.at, true) { arguments = parse_type_arguments(p, c, true); }
                if arguments >= 0 { p.nodes[id].first = arguments as i32; left = parse_call(p, c, id); }
                else if parse_kind(c) == T_LCURLY && !c.no_record && p.nodes[left].kind == N_NAME {
                    p.nodes[id].kind = N_TYPE_NAME; p.nodes[left].kind = N_TYPE_NAME;
                    left = parse_record(p, c, id);
                } else { left = id; }
            } else if kind == T_AS && !c.yield_value {
                let token = parse_next(c); let unchecked = parse_accept(c, T_NOT);
                let type_node = parse_type(p, c, true);
                left = parse_append_node(p, Node {
                    flags: if unchecked { F_UNSIGNED } else { 0 }, kind: N_CAST, token: token as i32,
                    left: left as i32, right: type_node as i32,
                });
            } else { return left; }
            continue;
        }
        postfix = false;
        // Preserve the original token even after consuming half of >>.
        let op = if kind == T_GT { c.tokens[c.at].kind as i64 } else { kind };
        let token = parse_next(c);
        let statement = c.statement; c.statement = false;
        let right = parse_expr(p, c, precedence + 1);
        c.statement = statement; c.ended = false;
        left = parse_append_node(p, Node {
            integer: op, kind: N_BINARY, token: token as i32,
            left: left as i32, right: right as i32,
        });
    }
}
recursive fn parse_expr_list(p: Program&, c: ParseCursor&, closing: i64) -> i64 {
    var first: i64 = -1; var last: i64 = -1;
    while parse_kind(c) != closing && parse_kind(c) != T_EOF {
        let at = c.at;
        let item = parse_subexpr(p, c, false); parse_link(p, first, last, item);
        if c.at == at { parse_error(p, c, "expression list made no progress"); break; }
        if !parse_accept(c, T_COMMA) { break; }
    }
    return first;
}
recursive fn parse_record(p: Program&, c: ParseCursor&, type_node: i64, fragment: bool = false) -> i64 {
    let token = parse_expect(p, c, T_LCURLY, "expected { in record literal");
    let id = parse_node(p, N_RECORD, token); p.nodes[id].left = type_node as i32;
    var first: i64 = -1; var last: i64 = -1; var named = 0; var positional = 0; var expanded = false;
    while parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF {
        let at = c.at;
        if parse_accept(c, T_DOTDOT) {
            if fragment { parse_error(p, c, "trailing .. belongs to the whole constructor"); }
            p.nodes[id].flags |= F_DEFAULT; break;
        }
        var init: i64 = -1;
        if parse_kind(c) == T_CONST && parse_ahead(c) == T_FOR {
            init = parse_const_for(p, c, 1); expanded = true;
        } else if parse_kind(c) == T_CONST && parse_ahead(c) == T_IF {
            init = parse_const_if(p, c, 1); expanded = true;
        } else {
            var name: i64 = -1;
            if parse_kind(c) == T_IDENT && parse_ahead(c) == T_COLON {
                name = parse_next(c); parse_next(c); named++;
            } else { positional++; }
            let value = parse_subexpr(p, c, false);
            init = parse_node(p, N_BINDING, name); p.nodes[init].right = value as i32;
        }
        parse_link(p, first, last, init);
        if c.at == at { parse_error(p, c, "record initializer made no progress"); break; }
        if !parse_accept(c, T_COMMA) { break; }
    }
    parse_expect_close(p, c, T_RCURLY, token, "expected } after record literal");
    if !expanded && named > 0 && positional > 0 { parse_error(p, c, "record literal mixes named and positional initializers"); }
    p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; return id;
}
// Tentatively parses `<` types `>` followed by `(`, `{` or `.ident`; a call's
// type arguments (call_only, x.f<T>(a)) only by `(`. Anything else rewinds:
// it was a comparison. No operand starts with `.`, so `a < b > .c` is none.
recursive fn parse_type_arguments(p: Program&, c: ParseCursor&, call_only: bool = false) -> i64 {
    let saved = c; let count = p.nodes.len;
    c.tentative = true; c.failed = false;
    parse_next(c);
    let arguments = parse_type_list(p, c, T_GT); parse_angle_end(p, c);
    var accepted = arguments >= 0 && !c.failed && parse_kind(c) == T_LPAREN;
    if !accepted && !call_only && arguments >= 0 && !c.failed {
        accepted = !c.no_record && parse_kind(c) == T_LCURLY || parse_kind(c) == T_DOT && parse_ahead(c) == T_IDENT;
    }
    if !accepted { c = saved; parse_rewind(p, count); return -1; }
    c.tentative = saved.tentative; c.failed = saved.failed; return arguments;
}
recursive fn parse_call(p: Program&, c: ParseCursor&, callee: i64) -> i64 {
    let open = parse_expect(p, c, T_LPAREN, "expected ( in call");
    let token = p.nodes[callee].token;
    let arguments = parse_expr_list(p, c, T_RPAREN);
    parse_expect_close(p, c, T_RPAREN, open, "expected ) after call arguments");
    let call = parse_append_node(p, Node {
        kind: N_CALL, token: token, first: arguments as i32, left: callee as i32,
    });
    if parse_kind(c) == T_LCURLY && !c.no_record {
        let trailing = parse_function_value(p, c); p.nodes[call].third = trailing as i32;
        if c.statement { c.ended = true; }
    }
    return call;
}
recursive fn parse_primary(p: Program&, c: ParseCursor&) -> i64 {
    let kind = parse_kind(c); let token = c.at;
    if c.const_condition && kind == T_IDENT && parse_ahead(c) == T_LT && (token_is(p, c.at, "has_default") || token_is(p, c.at, "same") || token_is(p, c.at, "holds_linear")) {
        // has_default<A> of an accessor binding, same<T1, T2> of two types, or
        // holds_linear<T> of one type.
        let same = token_is(p, c.at, "same");
        let holds = token_is(p, c.at, "holds_linear");
        let id = parse_node(p, N_NAME, parse_next(c)); parse_next(c);
        let arguments = parse_type_list(p, c, T_GT); p.nodes[id].first = arguments as i32; parse_angle_end(p, c);
        var count = 0; var argument = arguments;
        while argument >= 0 { count++; argument = p.nodes[argument].next; }
        if same && count != 2 { parse_error(p, c, "same takes exactly two types"); }
        if holds && count != 1 { parse_error(p, c, "holds_linear takes exactly one type"); }
        if !same && !holds && count != 1 { parse_error(p, c, "has_default takes one accessor binding"); }
        return id;
    }
    if kind == T_IDENT || kind == T_COLONCOLON {
        if c.in_coro > 0 && kind == T_IDENT && (c.tokens[c.at].flags & 0x7f) == CTX_YIELD {
            parse_error(p, c, "a yield inside a larger expression is written in parentheses: (yield ...)");
        }
        var id: i64 = -1;
        if kind == T_IDENT && (c.at + 1 >= c.end || (c.tokens[c.at + 1].kind != T_COLONCOLON && c.tokens[c.at + 1].kind != T_INVALID)) {
            let tok = parse_next(c);
            id = parse_simple_name(p, c, tok);
        } else {
            id = parse_qualified(p, c);
        }
        if parse_kind(c) == T_LT && parse_can_start_type_args(c, c.at, false) {
            let arguments = parse_type_arguments(p, c);
            if arguments >= 0 {
                p.nodes[id].first = arguments as i32;
                if parse_kind(c) == T_LPAREN { return parse_call(p, c, id); }
                p.nodes[id].kind = N_TYPE_NAME;
                var type_node = id;
                if parse_accept(c, T_DOT) {
                    let name = parse_expect(p, c, T_IDENT, "expected variant literal name");
                    if parse_kind(c) != T_LCURLY || c.no_record {
                        // Name<T>.Variant: a payload-less variant of the written enum type.
                        let member = parse_node(p, N_MEMBER, name);
                        p.nodes[member].left = id as i32; p.nodes[member].scope = c.namespace_token as i32; return member;
                    }
                    let variant = parse_node(p, N_TYPE_NAME, name);
                    p.nodes[variant].left = id as i32; type_node = variant;
                }
                return parse_record(p, c, type_node);
            }
        }
        if parse_kind(c) == T_LCURLY && !c.no_record {
            p.nodes[id].kind = N_TYPE_NAME; return parse_record(p, c, id);
        }
        return id;
    }
    if kind == T_FLTLIT || kind == T_STRLIT || kind == T_TRUE ||
       kind == T_FALSE || kind == T_NULLLIT || kind == T_SELF {
        parse_next(c); var node_kind = N_FLOAT;
        if kind == T_STRLIT { node_kind = N_STRING; }
        else if kind == T_TRUE || kind == T_FALSE { node_kind = N_BOOL; }
        else if kind == T_NULLLIT { node_kind = N_NULL; }
        else if kind == T_SELF { node_kind = N_NAME; }
        let literal: const Token& = c.tokens[token];
        let flags: i64 = if kind == T_STRLIT { literal.flags } else { 0 };
        return parse_append_node(p, Node {
            integer: if kind == T_TRUE { 1 } else { literal.integer },
            flags: flags,
            kind: node_kind, token: token as i32, scope: c.namespace_token as i32,
            // Only the IR dump needs the old literal integer prefix.
            aux: if kind == T_FLTLIT && p.dump_ir { token as i32 } else { -1 },
        });
    }
    if kind == T_LPAREN {
        parse_next(c); let id = parse_subexpr(p, c, false);
        parse_expect_close(p, c, T_RPAREN, token, "expected ) after expression"); return id;
    }
    if kind == T_LBRACKET {
        parse_next(c); let id = parse_node(p, N_ARRAY, token);
        var first: i64 = -1; var last: i64 = -1;
        if parse_accept(c, T_DOTDOT) {
            let capacity = parse_subexpr(p, c, false); p.nodes[id].third = capacity as i32;
        } else if parse_kind(c) != T_RBRACKET {
            let item = parse_subexpr(p, c, false); parse_link(p, first, last, item);
            if parse_accept(c, T_SEMI) {
                let count = parse_subexpr(p, c, false); p.nodes[id].right = count as i32; p.nodes[id].kind = N_FILL;
            } else {
                while parse_accept(c, T_COMMA) && parse_kind(c) != T_RBRACKET && parse_kind(c) != T_EOF {
                    let at = c.at; let element = parse_subexpr(p, c, false); parse_link(p, first, last, element);
                    if at == c.at { break; }
                }
            }
        }
        p.nodes[id].first = first as i32; p.nodes[id].last = last as i32;
        parse_expect_close(p, c, T_RBRACKET, token, "expected ] after array literal"); return id;
    }
    parse_error(p, c, "expected an expression");
    return parse_node(p, N_EMPTY, parse_next(c));
}
recursive fn parse_yield(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_next(c);
    var val: i64 = -1;
    let k = parse_kind(c);
    if k != T_SEMI && k != T_RCURLY && k != T_RPAREN && k != T_RBRACKET && k != T_COMMA && k != T_AS && k != T_EOF {
        let saved_yv = c.yield_value; let saved_st = c.statement; let saved_en = c.ended;
        c.yield_value = true; c.statement = false; c.ended = false;
        val = parse_expr(p, c);
        c.yield_value = saved_yv; c.statement = saved_st; c.ended = saved_en;
    }
    let id = parse_node(p, N_YIELD, token);
    p.nodes[id].left = val as i32;
    if parse_accept(c, T_AS) {
        p.nodes[id].flags |= F_EXPLICIT_PARAMS;
        var first: i64 = -1; var last: i64 = -1;
        if parse_kind(c) == T_LPAREN {
            let open = parse_next(c);
            loop {
                if parse_kind(c) != T_IDENT {
                    parse_error(p, c, "after a yield's value, `as` names the variants the yield accepts as its answer; a cast of the value is written yield (e as T)");
                    break;
                }
                let vt = parse_next(c);
                parse_link(p, first, last, parse_node(p, N_NAME, vt));
                if !parse_accept(c, T_COMMA) || parse_kind(c) == T_RPAREN { break; }
            }
            parse_expect_close(p, c, T_RPAREN, open, "expected ) after yield variant list");
        } else {
            if parse_kind(c) != T_IDENT {
                parse_error(p, c, "after a yield's value, `as` names the variants the yield accepts as its answer; a cast of the value is written yield (e as T)");
            } else {
                let vt = parse_next(c);
                parse_link(p, first, last, parse_node(p, N_NAME, vt));
            }
        }
        p.nodes[id].first = first as i32; p.nodes[id].last = last as i32;
    }
    return id;
}
recursive fn parse_control(p: Program&, c: ParseCursor&) -> i64 {
    let token = c.at; let kind = parse_kind(c); var id: i64 = -1;
    if kind == T_IF {
        parse_next(c); let condition = parse_subexpr(p, c, true); let yes = parse_block(p, c);
        var no: i64 = -1;
        if parse_accept(c, T_ELSE) {
            if parse_kind(c) == T_IF { no = parse_expr(p, c); } else { no = parse_block(p, c); }
        }
        id = parse_node(p, N_IF, token); p.nodes[id].left = condition as i32; p.nodes[id].right = yes as i32; p.nodes[id].third = no as i32;
    } else if kind == T_LCURLY || kind == T_BLOCK {
        if kind == T_BLOCK { parse_next(c); }
        id = parse_block(p, c);
        if kind == T_BLOCK { p.nodes[id].flags |= F_EARLY; }
    } else if kind == T_WHILE {
        parse_next(c); let condition = parse_subexpr(p, c, true); let body = parse_block(p, c);
        id = parse_node(p, N_WHILE, token); p.nodes[id].left = condition as i32; p.nodes[id].right = body as i32;
    } else if kind == T_LOOP {
        parse_next(c); let body = parse_block(p, c); id = parse_node(p, N_LOOP, token); p.nodes[id].right = body as i32;
    } else if kind == T_FOR { id = parse_for(p, c); }
    else if kind == T_MATCH { id = parse_match(p, c); }
    else if kind == T_RETURN {
        parse_next(c); var first: i64 = -1; var last: i64 = -1;
        if parse_kind(c) != T_SEMI && parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF && !parse_from(c) {
            loop {
                let value = parse_subexpr(p, c, c.no_record); parse_link(p, first, last, value);
                if !parse_accept(c, T_COMMA) { break; }
            }
        }
        var target: i64 = -1;
        if parse_from(c) { parse_next(c); target = parse_qualified(p, c); }
        id = parse_node(p, N_RETURN, token); p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; p.nodes[id].left = target as i32;
        if target >= 0 { p.nodes[id].flags |= F_NONLOCAL; }
        return id;
    } else if kind == T_BREAK {
        parse_next(c); var value: i64 = -1;
        if parse_kind(c) != T_SEMI && parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF { value = parse_subexpr(p, c, c.no_record); }
        id = parse_node(p, N_BREAK, token); p.nodes[id].left = value as i32; return id;
    } else if kind == T_CONTINUE { return parse_node(p, N_CONTINUE, parse_next(c)); }
    else if kind == T_GUARD {
        parse_error(p, c, "guard is a statement that guards the rest of its block");
        return parse_node(p, N_EMPTY, parse_next(c));
    } else if kind == T_DEFER {
        parse_error(p, c, "defer is a statement: it runs its body when the block it is in ends");
        return parse_node(p, N_EMPTY, parse_next(c));
    } else { return parse_expr(p, c, 1); }
    if c.statement { c.ended = true; } return id;
}
recursive fn parse_for(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_next(c); let byref = parse_accept(c, T_BITAND);
    var first: i64 = -1; var last: i64 = -1;
    let saved = c.for_binding; c.for_binding = true;
    for i in 0..2 {
        let name = parse_expect(p, c, T_IDENT, "expected for binding name");
        let binding = parse_node(p, N_BINDING, name);
        if i == 0 && byref { p.nodes[binding].flags |= F_REFERENCE; }
        if parse_accept(c, T_COLON) { let type_node = parse_type(p, c); p.nodes[binding].left = type_node as i32; }
        if first >= 0 && (name >= c.end || (c.tokens[name].flags & 0x7f) != CTX_UNDERSCORE) { parse_duplicate_walk(p, c, first, name); }
        parse_link(p, first, last, binding);
        if i != 0 || !parse_accept(c, T_COMMA) { break; }
    }
    c.for_binding = saved;
    parse_expect(p, c, T_IN, "expected in after for bindings");
    var iterable = parse_subexpr(p, c, true);
    if parse_accept(c, T_DOTDOT) {
        let end = parse_subexpr(p, c, true); let range = parse_node(p, N_RANGE, token);
        p.nodes[range].left = iterable as i32; p.nodes[range].right = end as i32; p.nodes[range].integer = T_DOTDOT; iterable = range;
    }
    let body = parse_block(p, c); let id = parse_node(p, N_FOR, token);
    p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; p.nodes[id].left = iterable as i32; p.nodes[id].right = body as i32;
    if byref { p.nodes[id].flags |= F_REFERENCE; } return id;
}
recursive fn parse_pattern_bound(p: Program&, c: ParseCursor&) -> i64 {
    let token = c.at; let negative = parse_accept(c, T_MINUS); var id: i64 = -1;
    if parse_kind(c) == T_IDENT || parse_kind(c) == T_COLONCOLON { id = parse_qualified(p, c); }
    else if parse_kind(c) == T_INTLIT {
        let value_token = parse_next(c); id = parse_node(p, N_INTEGER, value_token);
        p.nodes[id].integer = p.tokens[value_token].integer;
        if (p.tokens[value_token].flags & 1) != 0 { p.nodes[id].flags |= F_UNSIGNED; }
        if negative && p.tokens[value_token].integer != -9223372036854775808 && (p.tokens[value_token].flags & 1) != 0 {
            parse_error(p, c, "negated literal too large for i64");
        }
    } else { parse_error(p, c, "expected integer constant in match pattern"); id = parse_node(p, N_EMPTY, parse_next(c)); }
    if negative {
        let unary = parse_node(p, N_UNARY, token); p.nodes[unary].left = id as i32; p.nodes[unary].integer = T_MINUS; return unary;
    }
    return id;
}
recursive fn parse_pattern(p: Program&, c: ParseCursor&) -> i64 {
    let id = parse_node(p, N_PATTERN, c.at);
    if parse_ctx(c, CTX_UNDERSCORE) {
        parse_next(c); p.nodes[id].flags |= F_DEFAULT;
        if parse_kind(c) == T_COMMA { parse_error(p, c, "_ cannot be listed with other patterns"); }
        return id;
    }
    var first: i64 = -1; var last: i64 = -1;
    loop {
        var item = parse_pattern_bound(p, c);
        if parse_accept(c, T_DOTDOT) {
            let high = parse_pattern_bound(p, c); let range = parse_node(p, N_RANGE, p.nodes[item].token);
            p.nodes[range].left = item as i32; p.nodes[range].right = high as i32; item = range;
        }
        parse_link(p, first, last, item);
        if p.nodes[item].kind == N_NAME && (parse_kind(c) == T_BITAND || parse_kind(c) == T_IDENT) {
            if first != last { parse_error(p, c, "a list of patterns binds no payload"); }
            let byref = parse_accept(c, T_BITAND);
            let name = parse_expect(p, c, T_IDENT, "expected match payload binding"); let binder = parse_node(p, N_BINDING, name);
            if byref { p.nodes[binder].flags |= F_REFERENCE; }
            p.nodes[id].left = binder as i32;
            if parse_kind(c) == T_COMMA { parse_error(p, c, "a list of patterns binds no payload"); }
            break;
        }
        if !parse_accept(c, T_COMMA) { break; }
        if parse_ctx(c, CTX_UNDERSCORE) { parse_error(p, c, "_ cannot be listed with other patterns"); parse_next(c); break; }
    }
    p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; return id;
}
recursive fn parse_arms(p: Program&, c: ParseCursor&, owner: i64) {
    while parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF {
        let at = c.at; var arm: i64 = -1;
        if parse_kind(c) == T_CONST && parse_ahead(c) == T_FOR { arm = parse_const_for(p, c, 2); }
        else if parse_kind(c) == T_CONST && parse_ahead(c) == T_IF { arm = parse_const_if(p, c, 2); }
        else {
            let pattern = parse_pattern(p, c);
            parse_expect(p, c, T_FATARROW, "expected => after match pattern");
            let body = parse_subexpr(p, c, false); arm = parse_node(p, N_ARM, at);
            p.nodes[arm].left = pattern as i32; p.nodes[arm].right = body as i32;
        }
        append_child(p, owner, arm);
        if c.at == at { parse_error(p, c, "match arm made no progress"); break; }
        if !parse_accept(c, T_COMMA) { break; }
    }
}
recursive fn parse_match(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_next(c); let value = parse_subexpr(p, c, true);
    let id = parse_node(p, N_MATCH, token); p.nodes[id].left = value as i32;
    let open = parse_expect(p, c, T_LCURLY, "expected { after match value"); parse_arms(p, c, id);
    parse_expect_close(p, c, T_RCURLY, open, "expected } after match arms");
    if p.nodes[id].first < 0 { parse_error(p, c, "match must have at least one arm"); } return id;
}
recursive fn parse_const_for(p: Program&, c: ParseCursor&, context: i64) -> i64 {
    c.has_expansion = true;
    let token = parse_expect(p, c, T_CONST, "expected const"); parse_expect(p, c, T_FOR, "expected for after const");
    let id = parse_node(p, N_CONST_FOR, token);
    parse_expect(p, c, T_LT, "expected < after const for");
    var first: i64 = -1; var last: i64 = -1; var count = 0;
    while parse_kind(c) != T_GT && parse_kind(c) != T_SHR && parse_kind(c) != T_EOF {
        let at = c.at; let name = parse_expect(p, c, T_IDENT, "expected const for binding");
        parse_duplicate(p, c, first, name); let binder = parse_node(p, N_BINDING, name);
        parse_link(p, first, last, binder); count++;
        if c.at == at || !parse_accept(c, T_COMMA) { break; }
    }
    p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; parse_angle_end(p, c);
    parse_expect(p, c, T_IN, "expected in after const for bindings");
    var source: i64 = -1; var source_kind = 0;
    if parse_kind(c) == T_LBRACKET {
        let open = parse_next(c);
        source = parse_expr_list(p, c, T_RBRACKET); parse_expect_close(p, c, T_RBRACKET, open, "expected ] after const for constants");
    } else {
        if parse_word(p, c, "fields") { source_kind = 1; }
        else if parse_word(p, c, "types") { source_kind = 2; }
        else if parse_word(p, c, "variants") { source_kind = 3; }
        else { parse_error(p, c, "const for source requires fields<T>, variants<E>, types<...> or [constants]"); }
        parse_next(c); parse_expect(p, c, T_LT, "expected < after const for source");
        source = parse_type_list(p, c, T_GT); parse_angle_end(p, c);
        if (source_kind == 1 || source_kind == 3) && (source < 0 || p.nodes[source].next >= 0) {
            parse_error(p, c, "fields and variants require exactly one type");
        }
    }
    var arity = 1; if source_kind == 1 || source_kind == 3 { arity = 2; }
    if count != arity && !(source_kind == 1 && count == 3) { parse_error(p, c, "const for source has the wrong number of bindings"); }
    p.nodes[id].left = source as i32; p.nodes[id].integer = source_kind;
    var body: i64 = -1;
    if context == 1 { body = parse_record(p, c, -1, true); }
    else if context == 2 {
        let open = parse_expect(p, c, T_LCURLY, "expected { before const for arms"); body = parse_node(p, N_MATCH, open);
        parse_arms(p, c, body); parse_expect_close(p, c, T_RCURLY, open, "expected } after const for arms");
    } else { body = parse_block(p, c); }
    p.nodes[id].right = body as i32; return id;
}
// `const if c { ... } else const if d { ... } else { ... }`, each branch
// holding fragments of the enclosing list's context: 0 statements, 1
// constructor initializers, 2 match arms. A chain repeats `const`.
recursive fn parse_const_if(p: Program&, c: ParseCursor&, context: i64) -> i64 {
    c.has_expansion = true;
    let token = parse_expect(p, c, T_CONST, "expected const"); parse_expect(p, c, T_IF, "expected if after const");
    let id = parse_node(p, N_CONST_IF, token); p.nodes[id].integer = context;
    let saved = c.const_condition; c.const_condition = true;
    let condition = parse_subexpr(p, c, true); c.const_condition = saved;
    p.nodes[id].left = condition as i32;
    let body = parse_const_if_branch(p, c, context); p.nodes[id].right = body as i32;
    if parse_accept(c, T_ELSE) {
        if parse_kind(c) == T_IF {
            parse_error(p, c, "else if after const if: write else const if for a compile-time condition, or else { if ... } for a runtime one");
        }
        var other: i64 = -1;
        if parse_kind(c) == T_CONST && parse_ahead(c) == T_IF { other = parse_const_if(p, c, context); }
        else { other = parse_const_if_branch(p, c, context); }
        p.nodes[id].third = other as i32;
    }
    return id;
}
recursive fn parse_const_if_branch(p: Program&, c: ParseCursor&, context: i64) -> i64 {
    if context == 1 { return parse_record(p, c, -1, true); }
    if context == 2 {
        let open = parse_expect(p, c, T_LCURLY, "expected { before const if arms"); let body = parse_node(p, N_MATCH, open);
        parse_arms(p, c, body); parse_expect_close(p, c, T_RCURLY, open, "expected } after const if arms"); return body;
    }
    return parse_block(p, c);
}
recursive fn parse_generics(p: Program&, c: ParseCursor&, integer_parameters: bool = false) -> i64 {
    if !parse_accept(c, T_LT) { return -1; }
    var first: i64 = -1; var last: i64 = -1;
    loop {
        let at = c.at;
        let extent = integer_parameters && parse_accept(c, T_TI64);
        let token = parse_expect(p, c, T_IDENT, "expected type parameter name");
        parse_duplicate(p, c, first, token); let generic = parse_node(p, N_TYPE_PARAM, token);
        if extent { p.nodes[generic].integer = TYPE_I64; }
        else if parse_accept(c, T_COLON) { let bound = parse_type(p, c); p.nodes[generic].left = bound as i32; }
        parse_link(p, first, last, generic);
        if c.at == at || !parse_accept(c, T_COMMA) || parse_kind(c) == T_GT || parse_kind(c) == T_SHR { break; }
    }
    parse_angle_end(p, c); return first;
}
recursive fn parse_parameters(p: Program&, c: ParseCursor&, closing: i64, defaults: bool) -> i64 {
    var first: i64 = -1; var last: i64 = -1; var default_seen = false;
    while parse_kind(c) != closing && parse_kind(c) != T_EOF {
        let at = c.at; let mutable = parse_accept(c, T_VAR);
        let token = parse_expect(p, c, T_IDENT, "expected parameter name");
        parse_duplicate(p, c, first, token); let param = parse_node(p, N_PARAM, token);
        if mutable { p.nodes[param].flags |= F_VAR; }
        if parse_accept(c, T_COLON) { let type_node = parse_type(p, c); p.nodes[param].left = type_node as i32; }
        if defaults && parse_accept(c, T_ASSIGN) {
            if p.nodes[param].left < 0 { parse_error(p, c, "an untyped parameter cannot have a default"); }
            let value = parse_subexpr(p, c, false); p.nodes[param].right = value as i32; default_seen = true;
        } else if default_seen { parse_error(p, c, "only trailing parameters may have defaults"); }
        parse_link(p, first, last, param);
        if c.at == at || !parse_accept(c, T_COMMA) { break; }
    }
    return first;
}
recursive fn parse_function_value(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_expect(p, c, T_LCURLY, "expected { in function value");
    var params: i64 = -1; var explicit_params = false;
    if parse_kind(c) == T_IDENT || parse_kind(c) == T_VAR {
        let saved = c; let count = p.nodes.len;
        c.tentative = true; c.failed = false;
        params = parse_parameters(p, c, T_FATARROW, false);
        if !c.failed && parse_accept(c, T_FATARROW) {
            explicit_params = true; c.tentative = saved.tentative; c.failed = saved.failed;
            // Duplicate names are checked again now that the prefix is committed.
            var a = params;
            while a >= 0 {
                var b = p.nodes[a].next;
                while b >= 0 {
                    if same_name(p, p.nodes[a].token, p.nodes[b].token) { parse_error(p, c, "duplicate parameter name"); }
                    b = p.nodes[b].next;
                }
                a = p.nodes[a].next;
            }
        } else { c = saved; parse_rewind(p, count); params = -1; }
    }
    let body = parse_node(p, N_BLOCK, token); parse_block_body(p, c, body);
    let id = parse_node(p, N_FUNCTION_VALUE, token); p.nodes[id].first = params as i32; p.nodes[id].right = body as i32;
    if explicit_params { p.nodes[id].flags |= F_EXPLICIT_PARAMS; }
    p.nodes[id].scope = c.namespace_token as i32; return id;
}
recursive fn parse_clone_ast(p: Program&, node: i64) -> i64 {
    if node < 0 { return -1; }
    let orig = p.nodes[node];
    let id = parse_append_node(p, Node {
        integer: orig.integer, flags: orig.flags & ~F_HAS_EXTRA,
        kind: orig.kind, token: orig.token,
        scope: orig.scope, aux: orig.aux,
    });
    var ch = orig.first as i64; var cf: i64 = -1; var cl: i64 = -1;
    while ch >= 0 {
        parse_link(p, cf, cl, parse_clone_ast(p, ch));
        ch = p.nodes[ch].next;
    }
    p.nodes[id].first = cf as i32; p.nodes[id].last = cl as i32;
    if orig.left >= 0 {
        let nl = parse_clone_ast(p, orig.left);
        p.nodes[id].left = nl as i32;
        if orig.kind == N_FUNCTION || orig.kind == N_FUNCTION_VALUE || orig.kind == N_TYPE_FN || orig.kind == N_CONST_FOR {
            var old = p.nodes[orig.left].next as i64; var prev = nl;
            while old >= 0 {
                let cp = parse_clone_ast(p, old); p.nodes[prev].next = cp as i32; prev = cp;
                old = p.nodes[old].next;
            }
        }
    }
    if orig.right >= 0 { let nr = parse_clone_ast(p, orig.right); p.nodes[id].right = nr as i32; }
    if orig.third >= 0 {
        let nt = parse_clone_ast(p, orig.third);
        p.nodes[id].third = nt as i32;
        if orig.kind == N_FUNCTION || orig.kind == N_STRUCT || orig.kind == N_ENUM || orig.kind == N_ALIAS {
            var old = p.nodes[orig.third].next as i64; var prev = nt;
            while old >= 0 {
                let cp = parse_clone_ast(p, old); p.nodes[prev].next = cp as i32; prev = cp;
                old = p.nodes[old].next;
            }
        }
    }
    return id;
}
fn parse_clone_list(p: Program&, head: i64) -> i64 {
    var first: i64 = -1; var last: i64 = -1;
    var cur = head;
    while cur >= 0 {
        parse_link(p, first, last, parse_clone_ast(p, cur));
        cur = p.nodes[cur].next;
    }
    return first;
}
fn parse_coro_frame_ref_type(p: Program&, fn_node: i64) -> i64 {
    let fn_n = p.nodes[fn_node];
    let tn = parse_node(p, N_TYPE_NAME, fn_n.token);
    p.nodes[tn].scope = fn_n.scope;
    p.nodes[tn].integer = fn_n.token;
    p.nodes[tn].aux = 1;
    var af: i64 = -1; var al: i64 = -1;
    var gp = fn_n.third as i64;
    while gp >= 0 {
        let ga = parse_node(p, N_TYPE_NAME, p.nodes[gp].token);
        p.nodes[ga].integer = p.nodes[gp].token;
        p.nodes[ga].aux = 1;
        parse_link(p, af, al, ga);
        gp = p.nodes[gp].next;
    }
    p.nodes[tn].first = af as i32; p.nodes[tn].last = al as i32;
    let rf = parse_node(p, N_TYPE_REF, fn_n.token);
    p.nodes[rf].left = tn as i32;
    return rf;
}
fn parse_coro_state_field(p: Program&, base_tok: i64, frame_tok: i64, coro_tok: i64, field_tok: i64) -> i64 {
    let f_id = parse_node(p, N_NAME, frame_tok); p.nodes[f_id].integer = frame_tok; p.nodes[f_id].aux = 1;
    let m1 = parse_node(p, N_MEMBER, coro_tok); p.nodes[m1].left = f_id as i32;
    let m2 = parse_node(p, N_MEMBER, field_tok); p.nodes[m2].left = m1 as i32;
    return m2;
}
fn parse_declare_frame(p: Program&, fn_node: i64, yield_type_node: i64, resume_type_node: i64) {
    let fn_n = p.nodes[fn_node];
    let base_tok = fn_n.token as i64;
    let frame_struct = parse_node(p, N_STRUCT, base_tok);
    p.nodes[frame_struct].scope = fn_n.scope;
    p.nodes[frame_struct].flags = F_CORO | (fn_n.flags & F_DEPRECATED);
    let fg = parse_clone_list(p, fn_n.third);
    p.nodes[frame_struct].third = fg as i32;
    var param_count: i64 = 0;
    var pm = fn_n.first as i64;
    while pm >= 0 {
        let pn = p.nodes[pm];
        let fld = parse_node(p, N_FIELD, pn.token);
        let ft = parse_clone_ast(p, pn.left);
        let fd = parse_clone_ast(p, pn.right);
        p.nodes[fld].left = ft as i32; p.nodes[fld].right = fd as i32;
        if (pn.flags & F_VAR) == 0 { p.nodes[fld].flags |= F_CONST; }
        append_child(p, frame_struct, fld);
        param_count += 1;
        pm = pn.next;
    }
    let coro_tok = coro_synth_ident(p, base_tok, "coro#");
    let st_fld = parse_node(p, N_FIELD, coro_tok);
    p.nodes[st_fld].flags = F_HIDDEN;
    append_child(p, frame_struct, st_fld);

    var rname: u8[>..] = []; rname.append(token_text(p, base_tok)); rname.append("#resume");
    let rf_tok = coro_synth_ident(p, base_tok, rname[..]);
    let resume_fn = parse_node(p, N_FUNCTION, rf_tok);
    p.nodes[resume_fn].scope = fn_n.scope;
    p.nodes[resume_fn].flags = F_CORO_RESUME_FN | (fn_n.flags & F_CHECKFREE);
    let rg = parse_clone_list(p, fn_n.third);
    p.nodes[resume_fn].third = rg as i32;
    let frame_tok = coro_synth_ident(p, base_tok, "frame#");
    let fp = parse_node(p, N_PARAM, frame_tok);
    p.nodes[fp].left = parse_coro_frame_ref_type(p, fn_node) as i32;
    append_child(p, resume_fn, fp);
    if resume_type_node >= 0 {
        let res_tok = coro_synth_ident(p, base_tok, "resumed#");
        let rp = parse_node(p, N_PARAM, res_tok);
        p.nodes[rp].left = parse_clone_ast(p, resume_type_node) as i32;
        append_child(p, resume_fn, rp);
    }
    p.nodes[resume_fn].right = fn_n.right;

    var result_count: i64 = 0;
    var rt = fn_n.left as i64;
    while rt >= 0 { result_count += 1; rt = p.nodes[rt].next; }
    var result_fn: i64 = -1;
    if result_count > 0 {
        var xname: u8[>..] = []; xname.append(token_text(p, base_tok)); xname.append("#result");
        let xf_tok = coro_synth_ident(p, base_tok, xname[..]);
        result_fn = parse_node(p, N_FUNCTION, xf_tok);
        p.nodes[result_fn].scope = fn_n.scope;
        p.nodes[result_fn].flags = F_INLINE;
        p.nodes[result_fn].third = parse_clone_list(p, fn_n.third) as i32;
        p.nodes[result_fn].left = parse_clone_list(p, fn_n.left) as i32;
        let xfp = parse_node(p, N_PARAM, frame_tok);
        p.nodes[xfp].left = parse_coro_frame_ref_type(p, fn_node) as i32;
        append_child(p, result_fn, xfp);

        let tag_tok = coro_synth_ident(p, base_tok, "tag#");
        let tag_access = parse_coro_state_field(p, base_tok, frame_tok, coro_tok, tag_tok);
        let done_lit = parse_node(p, N_INTEGER, base_tok); p.nodes[done_lit].integer = CORO_TAG_DONE;
        let cond = parse_node(p, N_BINARY, base_tok); p.nodes[cond].integer = T_NEQ;
        p.nodes[cond].left = tag_access as i32; p.nodes[cond].right = done_lit as i32;
        var amsg: u8[>..] = []; amsg.append("result() of a coroutine that has not finished: coro fn ");
        amsg.append(token_text(p, base_tok));
        let msg_tok = coro_synth_string(p, base_tok, amsg[..]);
        let msg_node = parse_node(p, N_STRING, msg_tok);
        let abort_tok = coro_synth_ident(p, base_tok, "abort");
        let abort_id = parse_node(p, N_NAME, abort_tok); p.nodes[abort_id].integer = abort_tok; p.nodes[abort_id].aux = 1;
        let abort_call = parse_node(p, N_CALL, base_tok);
        p.nodes[abort_call].left = abort_id as i32; append_child(p, abort_call, msg_node);
        let fail_blk = parse_node(p, N_BLOCK, base_tok); append_child(p, fail_blk, abort_call);
        let guard_if = parse_node(p, N_IF, base_tok);
        p.nodes[guard_if].left = cond as i32; p.nodes[guard_if].right = fail_blk as i32;
        let ret_node = parse_node(p, N_RETURN, base_tok);
        var rf_first: i64 = -1; var rf_last: i64 = -1;
        for ri in 0..result_count {
            var rfn: u8[>..] = []; rfn.append("result#"); rfn.format(ri);
            let rftok = coro_synth_ident(p, base_tok, rfn[..]);
            parse_link(p, rf_first, rf_last, parse_coro_state_field(p, base_tok, frame_tok, coro_tok, rftok));
        }
        p.nodes[ret_node].first = rf_first as i32; p.nodes[ret_node].last = rf_last as i32;
        let xbody = parse_node(p, N_BLOCK, base_tok);
        append_child(p, xbody, guard_if);
        append_child(p, xbody, ret_node);
        p.nodes[result_fn].right = xbody as i32;
    }

    let decl_id = p.coro.decls.len;
    p.coro.decls.push(CoroDecl {
        fn_node: fn_node as i32,
        frame_struct: frame_struct as i32,
        resume_fn: resume_fn as i32,
        result_fn: result_fn as i32,
        yield_type_node: yield_type_node as i32,
        resume_type_node: resume_type_node as i32,
        param_count: param_count as i32,
        result_count: result_count as i32,
        deprecated: (fn_n.flags & F_DEPRECATED) != 0,
    });
    p.nodes[fn_node].aux = decl_id as i32;
    p.nodes[frame_struct].aux = decl_id as i32;
    p.nodes[resume_fn].aux = decl_id as i32;
    if result_fn >= 0 { p.nodes[result_fn].aux = decl_id as i32; }
}
recursive fn parse_function(p: Program&, c: ParseCursor&, nested: bool, inherited_extern: bool = false, library: i64 = -1) -> i64 {
    let start = c.at; var flags: i64 = 0; var symbol: i64 = -1;
    if inherited_extern { flags |= F_EXTERN; }
    if parse_deprecated(c) {
        flags |= F_DEPRECATED;
        parse_next(c);
        parse_accept(c, T_STRLIT);
    }
    if parse_trusted(c) { flags |= F_TRUSTED; parse_next(c); }
    if parse_checkfree(c) { flags |= F_CHECKFREE; parse_next(c); }
    if parse_accept(c, T_EXPORT) {
        flags |= F_EXPORT;
        if parse_kind(c) == T_STRLIT { symbol = parse_next(c); }
    }
    if parse_accept(c, T_EXTERN) {
        if inherited_extern { parse_error(p, c, "extern block members do not repeat extern"); }
        flags |= F_EXTERN;
        if parse_kind(c) == T_STRLIT {
            symbol = parse_next(c);
            if !library_token(p, symbol) && !c.tentative {
                var msg: u8[>..] = [];
                msg.append("deprecated extern symbol placement: write = "); msg.append(token_text(p, symbol));
                msg.append(" after the signature");
                warn(p, symbol, msg);
            }
        }
    }
    if parse_trusted(c) {
        if (flags & F_TRUSTED) != 0 { parse_error(p, c, "trusted repeated in a function declaration"); }
        flags |= F_TRUSTED; parse_next(c);
    }
    if parse_checkfree(c) { flags |= F_CHECKFREE; parse_next(c); }
    if parse_trusted(c) {
        if (flags & F_TRUSTED) != 0 { parse_error(p, c, "trusted repeated in a function declaration"); }
        flags |= F_TRUSTED; parse_next(c);
    }
    if parse_accept(c, T_SIMD) { flags |= F_SIMD; }
    if parse_inline(c) {
        flags |= F_INLINE; parse_next(c);
        if (flags & F_CHECKFREE) != 0 { p.saw_inline_checkfree = true; }
    }
    if parse_accept(c, T_RECURSIVE) { flags |= F_RECURSIVE; }
    if parse_coro(c) {
        if (flags & F_RECURSIVE) != 0 { parse_error(p, c, "coro fn cannot be recursive: its frame holds its whole call tree"); }
        if (flags & F_EXTERN) != 0 { parse_error(p, c, "extern fn cannot be a coro fn: it has no body to suspend"); }
        if (flags & F_EXPORT) != 0 { parse_error(p, c, "export fn cannot be a coro fn: C has no frame to resume it with"); }
        if (flags & F_INLINE) != 0 { parse_error(p, c, "coro fn cannot be inline: what a resume runs is its body already"); }
        if (flags & F_SIMD) != 0 { parse_error(p, c, "coro fn cannot be simd"); }
        if (flags & F_TRUSTED) != 0 { parse_error(p, c, "coro fn cannot be trusted"); }
        if nested { parse_error(p, c, "coro fn must be declared at top level"); }
        flags |= F_CORO; parse_next(c);
    }
    if parse_accept(c, T_THREADFN) { flags |= F_THREAD; }
    else { parse_expect(p, c, T_FN, "expected fn in function declaration"); }
    let saved_namespace = c.namespace_token; let name = parse_qualified(p, c, !nested);
    if nested && p.nodes[name].aux != 1 { parse_error(p, c, "nested functions cannot declare a namespace"); }
    let id = parse_node(p, N_FUNCTION, p.nodes[name].token); p.nodes[id].flags = flags;
    p.nodes[id].scope = c.namespace_token as i32; p.nodes[id].integer = symbol;
    if library >= 0 { p.nodes[id].aux = library as i32; }
    let generic = parse_generics(p, c, (flags & (F_CORO | F_EXTERN)) == 0); p.nodes[id].third = generic as i32;
    let open = parse_expect(p, c, T_LPAREN, "expected ( after function name");
    let params = parse_parameters(p, c, T_RPAREN, true); p.nodes[id].first = params as i32;
    parse_expect_close(p, c, T_RPAREN, open, "expected ) after function parameters");
    if parse_accept(c, T_ARROW) {
        var first: i64 = -1; var last: i64 = -1;
        loop {
            let at = c.at; let type_node = parse_type(p, c); parse_link(p, first, last, type_node);
            if c.at == at || !parse_accept(c, T_COMMA) { break; }
        }
        p.nodes[id].left = first as i32;
    }
    var yield_type_node: i64 = -1; var resume_type_node: i64 = -1;
    if (flags & F_CORO) != 0 {
        var pm = params;
        while pm >= 0 {
            if p.nodes[pm].left < 0 { parse_error(p, c, "coro fn parameter needs a type: the parameters are the fields of the coroutine's frame"); }
            pm = p.nodes[pm].next;
        }
        if parse_ctx(c, CTX_YIELD) { parse_next(c); yield_type_node = parse_type(p, c); }
        if parse_ctx(c, CTX_RESUME) { parse_next(c); resume_type_node = parse_type(p, c); }
        if parse_ctx(c, CTX_YIELD) { parse_error(p, c, "a coro fn's yield type is written before its resume type"); }
    }
    if (flags & F_EXTERN) != 0 {
        if parse_accept(c, T_ASSIGN) {
            if symbol >= 0 { parse_error(p, c, "extern function names its symbol twice"); }
            symbol = parse_expect(p, c, T_STRLIT, "extern symbol must be a string"); p.nodes[id].integer = symbol;
        }
        parse_expect(p, c, T_SEMI, "expected ; after extern signature");
    } else {
        if parse_kind(c) == T_ASSIGN { parse_error(p, c, "only extern functions take a symbol after their signature"); }
        var body: i64 = -1;
        if c.defer_bodies && !nested && (flags & F_CORO) == 0 && (parse_kind(c) == T_LCURLY || parse_kind(c) == T_LAZY_BODY) { body = parse_defer_body(p, c); }
        if body < 0 {
            let saved_function = c.function; c.function = id;
            if (flags & F_CORO) != 0 { c.in_coro += 1; }
            body = parse_block(p, c);
            if (flags & F_CORO) != 0 { c.in_coro -= 1; }
            c.function = saved_function;
        }
        p.nodes[id].right = body as i32;
    }
    if (flags & F_CORO) != 0 && !nested && (flags & F_EXTERN) == 0 {
        parse_declare_frame(p, id, yield_type_node, resume_type_node);
    }
    if (flags & F_EXPORT) != 0 && (flags & F_EXTERN) != 0 { parse_error(p, c, "export fn cannot be extern"); }
    if (flags & F_TRUSTED) != 0 && (flags & F_EXTERN) != 0 { parse_error(p, c, "extern fn cannot be trusted: its linear parameters and results are C's to account for already"); }
    if (flags & F_TRUSTED) != 0 && (flags & F_THREAD) != 0 { parse_error(p, c, "thread_fn cannot be trusted"); }
    if nested && (flags & (F_EXTERN | F_EXPORT | F_THREAD)) != 0 { parse_error(p, c, "extern, export and thread_fn declarations require top level"); }
    if (flags & F_EXTERN) != 0 && (flags & (F_CHECKFREE | F_SIMD | F_INLINE | F_THREAD)) != 0 { parse_error(p, c, "extern functions cannot be checkfree, simd, inline or thread_fn"); }
    if (flags & F_INLINE) != 0 && (flags & (F_EXPORT | F_SIMD | F_RECURSIVE | F_THREAD)) != 0 { parse_error(p, c, "inline conflicts with export, simd, recursive or thread_fn"); }
    if (flags & F_THREAD) != 0 {
        var param = params;
        while param >= 0 {
            if p.nodes[param].right >= 0 { parse_error(p, c, "thread_fn parameters cannot have defaults"); }
            param = p.nodes[param].next;
        }
    }
    c.namespace_token = saved_namespace;
    if c.at == start { parse_next(c); } return id;
}
recursive fn parse_variable(p: Program&, c: ParseCursor&, global: bool) -> i64 {
    var flags: i64 = 0;
    if parse_accept(c, T_REUSABLE) {
        flags |= F_REUSABLE;
        if parse_accept(c, T_LBRACKET) { parse_expect(p, c, T_RBRACKET, "expected ] after reusable["); flags |= F_REUSABLE_SLICES; }
    }
    if parse_accept(c, T_VAR) { flags |= F_VAR; }
    else if parse_accept(c, T_CONST) { flags |= F_CONST; }
    else { parse_expect(p, c, T_LET, "expected let, var or const"); }
    var first: i64 = -1; var last: i64 = -1; var names = 0;
    let saved_namespace = c.namespace_token;
    loop {
        let at = c.at; let name = parse_qualified(p, c, global);
        if !global && p.nodes[name].aux != 1 { parse_error(p, c, "local variables cannot declare a namespace"); }
        let binding = parse_node(p, N_BINDING, p.nodes[name].token); p.nodes[binding].scope = c.namespace_token as i32;
        if first >= 0 && (global || (c.tokens[p.nodes[name].token].flags & 0x7f) != CTX_UNDERSCORE) { parse_duplicate_walk(p, c, first, p.nodes[name].token); }
        parse_link(p, first, last, binding); names++;
        if c.at == at || !parse_accept(c, T_COMMA) { break; }
    }
    let id = parse_node(p, N_VARIABLE, p.nodes[first].token); p.nodes[id].scope = c.namespace_token as i32;
    p.nodes[id].flags = flags;
    if names > 1 { p.nodes[id].first = first as i32; p.nodes[id].last = last as i32; p.nodes[id].flags |= F_MULTI; }
    if parse_accept(c, T_COLON) { let type_node = parse_type(p, c); p.nodes[id].left = type_node as i32; }
    let byref = parse_accept(c, T_DOTASSIGN);
    if byref { p.nodes[id].flags |= F_REFERENCE; }
    if byref || parse_accept(c, T_ASSIGN) {
        var initial: i64 = -1; var tail: i64 = -1;
        loop {
            let at = c.at; let value = parse_subexpr(p, c, false); parse_link(p, initial, tail, value);
            if c.at == at || !parse_accept(c, T_COMMA) { break; }
        }
        p.nodes[id].right = initial as i32;
    }
    if global && names != 1 { parse_error(p, c, "global declarations declare a single name"); }
    if global && p.nodes[id].right < 0 && (flags & F_VAR) == 0 { parse_error(p, c, "let and const globals require an initializer"); }
    c.namespace_token = saved_namespace; return id;
}
recursive fn parse_fields(p: Program&, c: ParseCursor&, owner: i64) {
    while parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF {
        let at = c.at; var field: i64 = -1;
        if parse_accept(c, T_PAD) {
            field = parse_node(p, N_FIELD, at); p.nodes[field].flags |= F_PAD;
            if parse_kind(c) == T_INTLIT { let size = parse_next(c); p.nodes[field].integer = p.tokens[size].integer; }
            else { p.nodes[field].flags |= F_DEFAULT; }
        } else {
            let constq = parse_accept(c, T_CONST); let immutable = constq || parse_accept(c, T_LET);
            let name = parse_expect(p, c, T_IDENT, "expected field name");
            parse_duplicate(p, c, p.nodes[owner].first, name);
            parse_expect(p, c, T_COLON, "expected : after field name"); let type_node = parse_type(p, c);
            if constq { p.nodes[type_node].flags |= TF_CONST; }
            field = parse_node(p, N_FIELD, name); p.nodes[field].left = type_node as i32;
            if immutable { p.nodes[field].flags |= F_CONST; }
            if parse_accept(c, T_ASSIGN) { let value = parse_subexpr(p, c, false); p.nodes[field].right = value as i32; }
        }
        append_child(p, owner, field);
        if c.at == at { parse_error(p, c, "field declaration made no progress"); break; }
        if !parse_accept(c, T_COMMA) { break; }
    }
}
recursive fn parse_aggregate(p: Program&, c: ParseCursor&) -> i64 {
    let kind = parse_kind(c); parse_next(c);
    let saved_namespace = c.namespace_token; let name = parse_qualified(p, c, true);
    var node_kind = N_STRUCT; if kind == T_ENUM { node_kind = N_ENUM; }
    let id = parse_node(p, node_kind, p.nodes[name].token); p.nodes[id].scope = c.namespace_token as i32;
    let generic = parse_generics(p, c); p.nodes[id].third = generic as i32;
    let open = parse_expect(p, c, T_LCURLY, "expected { in aggregate declaration");
    if kind == T_STRUCT { parse_fields(p, c, id); }
    else {
        while parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF {
            let at = c.at; let token = parse_expect(p, c, T_IDENT, "expected enum variant name");
            parse_duplicate(p, c, p.nodes[id].first, token); let variant = parse_node(p, N_VARIANT, token);
            if parse_kind(c) == T_LCURLY {
                let vopen = parse_next(c);
                p.nodes[variant].flags |= F_EXPLICIT_PARAMS; parse_fields(p, c, variant);
                parse_expect_close(p, c, T_RCURLY, vopen, "expected } after variant fields");
            }
            append_child(p, id, variant);
            if c.at == at || !parse_accept(c, T_COMMA) { break; }
        }
    }
    parse_expect_close(p, c, T_RCURLY, open, "expected } after aggregate declaration");
    c.namespace_token = saved_namespace; return id;
}
fn parse_assignment(kind: i64) -> bool {
    return kind == T_ASSIGN || kind == T_DOTASSIGN || kind >= T_PLUSEQ && kind <= T_XOREQ || kind == T_SHLEQ || kind == T_SHREQ;
}
inline fn parse_function_start(c: ParseCursor&) -> bool {
    let kind = parse_kind(c);
    if kind == T_IDENT {
        let fl = c.tokens[c.at].flags & 0x7f;
        if fl == 0 || fl > CTX_CORO { return false; }
        return parse_inline(c) || parse_checkfree(c) || parse_trusted(c) || parse_deprecated(c) || parse_coro(c);
    }
    return kind == T_FN || kind == T_RECURSIVE || kind == T_THREADFN || kind == T_EXTERN || kind == T_EXPORT || kind == T_SIMD;
}
// A library function body is skipped to its matching brace and kept as a
// placeholder block; parse_deferred_body parses it when the checker needs it.
// Unbalanced braces parse eagerly, so their diagnostics are unchanged.
fn parse_defer_body(p: Program&, c: ParseCursor&) -> i64 {
    let open = c.at; var depth = 0; var at = open;
    while at < c.end {
        let kind = p.tokens[at].kind;
        if kind == T_LCURLY || kind == T_LAZY_BODY { depth++; }
        else if kind == T_RCURLY { depth--; if depth == 0 { break; } }
        else if kind == T_EOF { return -1; }
        at++;
    }
    if at >= c.end || depth != 0 { return -1; }
    let body = parse_node(p, N_BLOCK, open);
    p.nodes[body].flags = F_DEFERRED; p.nodes[body].integer = open + 1; p.nodes[body].left = c.namespace_token as i32;
    c.at = at; parse_next(c);
    return body;
}
fn parse_lex_block_body(p: Program&, open: i64, start_in: i64, namespace_token: i64, function_node: i64, body: i64) {
    let source = p.tokens[open].source;
    var start = start_in; var end = p.sources[source].token_end;
    if p.tokens[open].kind == T_LAZY_BODY {
        // Keep p.tokens[open] intact as T_LAZY_BODY so repeated clones/reparses can re-lex safely.
        let brace = p.tokens[open];
        var l = LexCursor { source: source, at: brace.end, end: brace.integer + 1, line: brace.line };
        start = p.tokens.len; lex_tokens(p, l); end = p.tokens.len;
    }
    var c = ParseCursor { source: source, at: start, end: end, tokens: p.tokens[..end],
                          namespace_token: namespace_token, function: function_node,
                          in_coro: if function_node >= 0 && (p.nodes[function_node].flags & F_CORO) != 0 { 1 } else { 0 } };
    parse_refresh(c);
    parse_block_body(p, c, body);
    if function_node >= 0 && c.failed { p.nodes[function_node].flags |= F_BROKEN; }
    if c.has_expansion {
        var bindings: ExpansionBinding[>..] = [];
        expansion_walk(p, if function_node >= 0 { function_node } else { body }, bindings);
    }
}
fn parse_deferred_body(p: Program&, function_node: i64) {
    if function_node < 0 { return; }
    let body = p.nodes[function_node].right;
    if body < 0 || (p.nodes[body].flags & F_DEFERRED) == 0 { return; }
    let open = p.nodes[body].token; let start = p.nodes[body].integer; let namespace_token = p.nodes[body].left;
    p.nodes[body].flags = 0; p.nodes[body].integer = 0; p.nodes[body].left = -1;
    parse_lex_block_body(p, open, start, namespace_token, function_node, body);
}
// Re-parse a top-level `{ ... }` function body into a scratch node pool on demand
// when specialization needs pristine syntax for an already-checked function.
fn parse_reparse_function_body(p: Program&, open: i64, namespace_token: i64) -> i64 {
    let body = parse_node(p, N_BLOCK, open);
    parse_lex_block_body(p, open, open + 1, namespace_token, -1, body);
    return body;
}
recursive fn parse_assign_tail(p: Program&, c: ParseCursor&, node: i64) -> i64, bool {
    if parse_assignment(parse_kind(c)) {
        let operator = parse_next(c); let right = parse_subexpr(p, c, false); let assign = parse_node(p, N_ASSIGN, operator);
        p.nodes[assign].left = node as i32; p.nodes[assign].right = right as i32; p.nodes[assign].integer = p.tokens[operator].kind;
        parse_expect(p, c, T_SEMI, "expected ; after assignment"); return assign, true;
    }
    if parse_kind(c) == T_INC || parse_kind(c) == T_DEC {
        let operator = parse_next(c); let assign = parse_node(p, N_ASSIGN, operator);
        p.nodes[assign].left = node as i32; p.nodes[assign].integer = p.tokens[operator].kind;
        parse_expect(p, c, T_SEMI, "expected ; after increment"); return assign, true;
    }
    if parse_kind(c) == T_COMMA {
        let assign = parse_node(p, N_MULTI_ASSIGN, c.at); append_child(p, assign, node);
        while parse_accept(c, T_COMMA) { let target = parse_subexpr(p, c, false); append_child(p, assign, target); }
        parse_expect(p, c, T_ASSIGN, "multiple assignment requires = and a call's results");
        let right = parse_subexpr(p, c, false); p.nodes[assign].right = right as i32; p.nodes[assign].integer = T_ASSIGN;
        parse_expect(p, c, T_SEMI, "expected ; after multiple assignment"); return assign, true;
    }
    return node, false;
}
// `defer { ... }` or `defer statement;`: the body is a block either way.
recursive fn parse_defer(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_next(c); let id = parse_node(p, N_DEFER, token);
    if parse_kind(c) == T_LCURLY {
        let body = parse_block(p, c); p.nodes[id].right = body as i32; parse_accept(c, T_SEMI); return id;
    }
    let kind = parse_kind(c);
    if kind == T_LET || kind == T_VAR || kind == T_CONST || kind == T_REUSABLE || kind == T_GUARD || kind == T_DEFER || parse_function_start(c) {
        var message: u8[>..] = []; message.append("defer takes a statement or a block, not `"); message.append(token_text(p, c.at)); message.append("`");
        parse_error(p, c, message);
    }
    let body = parse_node(p, N_BLOCK, token); p.nodes[id].right = body as i32;
    let statement = c.statement; let ended = c.ended;
    c.statement = true; c.ended = false; var node = parse_expr(p, c); c.statement = false;
    let expression_ended = c.ended; c.ended = false;
    var assigned = false;
    if !expression_ended { node, assigned = parse_assign_tail(p, c, node); }
    if !assigned {
        if !expression_ended { parse_expect(p, c, T_SEMI, "expected ; after deferred statement"); }
        else { parse_accept(c, T_SEMI); }
    }
    append_child(p, body, node);
    c.statement = statement; c.ended = ended; return id;
}
recursive fn parse_block(p: Program&, c: ParseCursor&) -> i64 {
    let token = parse_expect(p, c, T_LCURLY, "expected { before block"); let id = parse_node(p, N_BLOCK, token);
    if p.tokens[token].kind != T_LCURLY { return id; }
    parse_block_body(p, c, id); return id;
}
inline fn parse_at_const_assert(c: ParseCursor&) -> bool {
    if parse_kind(c) != T_CONST || parse_ahead(c) != T_IDENT || (c.tokens[c.at + 1].flags & 0x7f) != CTX_ASSERT { return false; }
    let after = parse_ahead(c, 2);
    return after != T_ASSIGN && after != T_COLON && after != T_COMMA && after != T_DOTASSIGN;
}
fn parse_const_assert(p: Program&, c: ParseCursor&) -> i64 {
    c.has_expansion = true;
    let token = parse_next(c); parse_next(c);
    let saved_cond = c.const_condition; c.const_condition = true;
    let condition = parse_subexpr(p, c, false);
    c.const_condition = saved_cond;
    parse_expect(p, c, T_COMMA, "expected ',' in const assert, which takes a message after its condition");
    var message: i64 = -1;
    if parse_kind(c) == T_STRLIT { message = parse_node(p, N_STRING, parse_next(c)); }
    else { parse_error(p, c, "const assert takes a string literal as its message"); }
    parse_expect(p, c, T_SEMI, "expected ; after const assert");
    let node = parse_node(p, N_CONST_ASSERT, token);
    p.nodes[node].left = condition as i32; p.nodes[node].right = message as i32;
    return node;
}
recursive fn parse_block_body(p: Program&, c: ParseCursor&, body_node: i64) {
    let statement = c.statement; let ended = c.ended; let restricted = c.no_record; let saved_yv = c.yield_value;
    c.statement = false; c.ended = false; c.no_record = false; c.yield_value = false;
    while parse_kind(c) != T_EOF {
        if parse_accept(c, T_RCURLY) { c.statement = statement; c.ended = ended; c.no_record = restricted; c.yield_value = saved_yv; return; }
        let at = c.at; let errors = p.diagnostics.len; var node: i64 = -1;
        let kind = parse_kind(c);
        if kind == T_CONST && parse_ahead(c) == T_FOR { node = parse_const_for(p, c, 0); p.nodes[body_node].flags |= F_BLOCK_HAS_DECL; }
        else if kind == T_CONST && parse_ahead(c) == T_IF { node = parse_const_if(p, c, 0); p.nodes[body_node].flags |= F_BLOCK_HAS_DECL; }
        else if parse_at_const_assert(c) { node = parse_const_assert(p, c); }
        else if kind == T_DEFER { node = parse_defer(p, c); }
        else if kind == T_LET || kind == T_VAR || kind == T_CONST || kind == T_REUSABLE {
            node = parse_variable(p, c, false); parse_expect(p, c, T_SEMI, "expected ; after variable declaration");
        } else if parse_function_start(c) { node = parse_function(p, c, true); p.nodes[body_node].flags |= F_BLOCK_HAS_DECL; }
        else if kind == T_GUARD {
            let token = parse_next(c); let condition = parse_subexpr(p, c, true); var no: i64 = -1;
            if parse_accept(c, T_ELSE) { no = parse_block(p, c); parse_accept(c, T_SEMI); }
            else { parse_expect(p, c, T_SEMI, "expected ; after guard condition"); }
            let rest = parse_node(p, N_BLOCK, token); parse_block_body(p, c, rest);
            node = parse_node(p, N_IF, token); p.nodes[node].left = condition as i32; p.nodes[node].right = rest as i32; p.nodes[node].third = no as i32;
            if (p.nodes[rest].flags & F_TAIL) != 0 { p.nodes[node].flags |= F_TAIL; p.nodes[body_node].flags |= F_TAIL; }
            append_child(p, body_node, node); c.statement = statement; c.ended = ended; c.no_record = restricted; c.yield_value = saved_yv; return;
        } else {
            c.statement = true; c.ended = false; node = parse_expr(p, c); c.statement = false;
            let expression_ended = c.ended; c.ended = false;
            var assigned = false;
            if !expression_ended { node, assigned = parse_assign_tail(p, c, node); }
            if !assigned {
                if parse_accept(c, T_SEMI) {
                } else if parse_kind(c) == T_RCURLY {
                    p.nodes[node].flags |= F_TAIL; p.nodes[body_node].flags |= F_TAIL;
                    append_child(p, body_node, node); parse_next(c);
                    c.statement = statement; c.ended = ended; c.no_record = restricted; c.yield_value = saved_yv; return;
                } else if !expression_ended {
                    if node >= 0 && p.nodes[node].kind == N_NAME && (p.tokens[p.nodes[node].token].flags & 0x7f) == CTX_YIELD {
                        parse_error(p, c, "yield suspends a coro fn, and this is not the body of one");
                    } else {
                        parse_error(p, c, "expected ; after expression");
                    }
                }
            }
        }
        if node >= 0 { append_child(p, body_node, node); }
        if c.at == at {
            parse_error(p, c, "statement made no progress"); parse_next(c);
        } else if !c.tentative && p.diagnostics.len > errors {
            p.nodes[body_node].flags |= F_BROKEN;
            // Stop before a block close; its owner still consumes it.
            if parse_kind(c) != T_RCURLY { parse_resync(p, c, false); }
        }
    }
    let open_tok = p.nodes[body_node].token;
    if open_tok >= 0 && open_tok < p.tokens.len && p.tokens[open_tok].kind == T_LCURLY {
        c.failed = true;
        if !c.tentative && !parse_at_fatal_eof(c) {
            var full: u8[>..] = [];
            full.append("expected } before end of file\n  note: opening `{` at ");
            format_token_location(p, open_tok, full);
            diagnose(p, c.at, full);
        }
    } else {
        parse_error(p, c, "expected } before end of file");
    }
    c.statement = statement; c.ended = ended; c.no_record = restricted; c.yield_value = saved_yv;
}
fn parse_ns_error(p: Program&, c: ParseCursor&, prefix: const u8[:], tok: i64, suffix: const u8[:]) {
    var msg: u8[>..] = []; msg.append(prefix); msg.append(token_text(p, tok)); msg.append(suffix);
    parse_error(p, c, msg);
}
recursive fn parse_top(p: Program&, c: ParseCursor&) -> i64 {
    c.namespace_token = c.file_namespace;
    let token = c.at; let kind = parse_kind(c);
    if kind == T_NAMESPACE {
        parse_next(c);
        if parse_kind(c) == T_IDENT && parse_ahead(c) == T_ASSIGN {
            let name = parse_next(c);
            parse_next(c);
            if c.declaration_seen { parse_error(p, c, "a namespace alias must precede all declarations"); }
            let target = parse_expect(p, c, T_IDENT, "expected namespace name after =");
            parse_expect(p, c, T_SEMI, "expected ; after namespace alias");
            if same_name(p, name, target) { parse_ns_error(p, c, "namespace alias ", name, " names itself"); }
            else if c.file_namespace >= 0 && same_name(p, name, c.file_namespace) { parse_ns_error(p, c, "namespace alias ", name, " is this file's own namespace"); }
            else if parse_find_ns_alias(p, c, name) >= 0 { parse_ns_error(p, c, "namespace alias ", name, " declared twice in this file"); }
            else {
                let chained = parse_find_ns_alias(p, c, target);
                if chained >= 0 {
                    parse_diag_ns_alias(p, c, "a namespace alias names a namespace, not an alias: ", target, chained);
                }
            }
            c.has_ns_alias = true;
            let id = parse_node(p, N_NAMESPACE, name);
            p.nodes[id].scope = target as i32; p.nodes[id].flags |= F_REFERENCE;
            return id;
        }
        if c.file_namespace >= 0 { parse_error(p, c, "namespace declared twice in this file"); }
        if c.declaration_seen { parse_error(p, c, "namespace must precede all declarations"); }
        let name = parse_expect(p, c, T_IDENT, "expected namespace name");
        if parse_find_ns_alias(p, c, name) >= 0 { parse_ns_error(p, c, "namespace ", name, " is an alias in this file"); }
        c.file_namespace = name; c.namespace_token = name;
        parse_expect(p, c, T_SEMI, "expected ; after namespace declaration"); return parse_node(p, N_NAMESPACE, name);
    }
    if kind == T_IMPORT {
        parse_next(c); let relative = parse_accept(c, T_DOT);
        let name = parse_expect(p, c, T_IDENT, "expected import name"); let id = parse_node(p, N_IMPORT, name);
        p.nodes[id].integer = name; var end = name;
        while parse_accept(c, T_DOT) { end = parse_expect(p, c, T_IDENT, "expected import path component"); }
        p.nodes[id].aux = end as i32;
        if relative { p.nodes[id].flags |= F_REFERENCE; }
        if parse_ctx(c, CTX_FROM) {
            if relative || end != name { parse_error(p, c, "a sourced import names one package"); }
            parse_next(c); let source = parse_expect(p, c, T_STRLIT, "expected package source string after from"); p.nodes[id].left = source as i32;
        }
        parse_expect(p, c, T_SEMI, "expected ; after import"); return id;
    }
    c.declaration_seen = true;
    // Contextual: a variable, field or function named root remains a name.
    if kind == T_IDENT && (c.tokens[c.at].flags & 0x7f) == CTX_ROOT && parse_ahead(c) == T_STRUCT {
        parse_next(c); let id = parse_aggregate(p, c); p.nodes[id].flags |= F_ROOT; return id;
    }
    if kind == T_STRUCT || kind == T_ENUM { return parse_aggregate(p, c); }
    if kind == T_TYPE {
        parse_next(c); let name = parse_qualified(p, c, true); let id = parse_node(p, N_ALIAS, p.nodes[name].token);
        p.nodes[id].scope = c.namespace_token as i32; parse_expect(p, c, T_ASSIGN, "expected = in type alias");
        let type_node = parse_type(p, c); p.nodes[id].left = type_node as i32;
        parse_expect(p, c, T_SEMI, "expected ; after type alias"); return id;
    }
    if kind == T_EXTERN && (parse_ahead(c) == T_LCURLY || parse_ahead(c) == T_STRLIT && parse_ahead(c, 2) == T_LCURLY) {
        parse_next(c); let library = parse_expect(p, c, T_STRLIT, "extern block requires a library string");
        let id = parse_node(p, N_EXTERN, library); parse_expect(p, c, T_LCURLY, "expected { in extern block");
        while parse_kind(c) != T_RCURLY && parse_kind(c) != T_EOF {
            let at = c.at; let member = parse_function(p, c, false, true, library); append_child(p, id, member);
            if c.at == at { parse_error(p, c, "extern declaration made no progress"); parse_next(c); }
        }
        parse_expect(p, c, T_RCURLY, "expected } after extern block"); return id;
    }
    if parse_function_start(c) { return parse_function(p, c, false); }
    if kind == T_LET || kind == T_VAR || kind == T_CONST || kind == T_REUSABLE {
        let id = parse_variable(p, c, true); parse_expect(p, c, T_SEMI, "expected ; after global declaration"); return id;
    }
    parse_error(p, c, "expected top-level declaration"); parse_next(c); return parse_node(p, N_EMPTY, token);
}
fn parse_source(p: Program&, source_id: i64, bind_names: bool = true) -> i64, bool {
    if source_id < 0 || source_id >= p.sources.len { diagnose_at(p, 0, 0, 0, "invalid source ID"); return -1, false; }
    if p.sources[source_id].token_end <= p.sources[source_id].token_start { lex_source(p, source_id); }
    let source = p.sources[source_id];
    var c = ParseCursor { source: source_id, at: source.token_start, end: source.token_end,
                          tokens: p.tokens[..source.token_end], defer_bodies: source.library };
    parse_refresh(c);
    let root = parse_node(p, N_MODULE, c.at); p.sources[source_id].root = root; c.root = root;
    while parse_kind(c) != T_EOF {
        let at = c.at; c.failed = false;
        let declaration = parse_top(p, c); append_child(p, root, declaration);
        if c.at == at { parse_error(p, c, "declaration made no progress"); parse_next(c); }
        if c.failed && parse_kind(c) != T_EOF {
            p.nodes[declaration].flags |= F_BROKEN;
            if !parse_function_start(c) && parse_kind(c) != T_STRUCT && parse_kind(c) != T_ENUM && parse_kind(c) != T_TYPE && parse_kind(c) != T_IMPORT && parse_kind(c) != T_NAMESPACE && parse_kind(c) != T_LET && parse_kind(c) != T_VAR && parse_kind(c) != T_CONST {
                parse_resync(p, c, true);
            }
        }
    }
    if c.has_expansion && bind_names { bind_expansion_names(p, root); }
    return root, c.has_expansion;
}

// Relocate the fields initialized by parsing. Auxiliary and semantic fields
// keep their default values except for the token spans and extern names below.
inline fn parse_rebase_index(index: i32, base: i32) -> i32 {
    return index + (base & ~(index >> 31));
}
inline fn parse_rebase_node(node: Node, token_base: i64, node_base: i64) -> Node {
    var n = node;
    let tb = token_base as i32;
    let nb = node_base as i32;
    let imported = n.kind == N_IMPORT;
    let deferred = n.kind == N_BLOCK && (n.flags & F_DEFERRED) != 0;
    let function = n.kind == N_FUNCTION;
    let qualified = (n.kind == N_NAME || n.kind == N_TYPE_NAME) && n.aux >= 0;
    n.token = parse_rebase_index(n.token, tb);
    n.scope = parse_rebase_index(n.scope, tb); // Namespace token until checking.
    n.first = parse_rebase_index(n.first, nb);
    n.last = parse_rebase_index(n.last, nb);
    n.next = parse_rebase_index(n.next, nb);
    n.left = parse_rebase_index(n.left, if imported || deferred { tb } else { nb });
    n.right = parse_rebase_index(n.right, nb);
    n.third = parse_rebase_index(n.third, nb);
    if imported || deferred || qualified || function && n.integer >= 0 {
        n.integer = n.integer + token_base;
    }
    if imported || (function || n.kind == N_FLOAT) && n.aux >= 0 { n.aux += tb; }
    return n;
}
