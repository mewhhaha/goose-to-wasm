import model;

// Short keywords have distinct slots in the high seven bits of the product
// of their little-endian bytes and LEX_KW8_MUL. Compare the entire word
// before accepting a match. The lexer handles longer keywords separately.
let LEX_KW8_PACKED: u64[128] = [
    0, 0, 0, 0, 127970521019507, 128017564328310, 14441, 0,
    0, 0, 0, 1684892019, 7499622, 0, 0, 1819242338,
    0, 0, 0, 1702063205, 1702195828, 0, 6578544, 0,
    1836412517, 0, 14453, 0, 448345170285, 0, 0, 0,
    461229747298, 0, 0, 7496054, 3289958, 3421798, 0, 0,
    0, 28265, 0, 7308324466003895666, 0, 0, 0, 0,
    29537, 1701869940, 3551593, 0, 0, 0, 121437607458917, 0,
    0, 0, 0, 0, 0, 1886351212, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 3551605,
    0, 0, 0, 7628140, 0, 0, 0, 1718379891,
    0, 0, 461195539042, 0, 128034844735589, 0, 0, 0,
    491327481188, 7310870969309884259, 0, 0, 0, 0, 0, 0,
    431415719271, 0, 0, 0, 28262, 1819047278, 0, 500152823651,
    121437875889522, 3289961, 3421801, 0, 0, 0, 0, 0,
    26217, 0, 0, 0, 0, 0, 0, 0,
    435728179558, 0, 0, 435610544247, 128034844732777, 0, 3289973, 3421813,
];
let LEX_KW8_KIND: u8[128] = [
    0, 0, 0, 0, T_STRUCT as u8, T_TVARINT as u8, T_TI8 as u8, 0,
    0, 0, 0, T_SIMD as u8, T_FOR as u8, 0, 0, T_TBOOL as u8,
    0, 0, 0, T_ELSE as u8, T_TRUE as u8, 0, T_PAD as u8, 0,
    T_ENUM as u8, 0, T_TU8 as u8, 0, T_MATCH as u8, 0, 0, 0,
    T_BLOCK as u8, 0, 0, T_VAR as u8, T_TF32 as u8, T_TF64 as u8, 0, 0,
    0, T_IN as u8, 0, T_REUSABLE as u8, 0, 0, 0, 0,
    T_AS as u8, T_TYPE as u8, T_TI16 as u8, 0, 0, 0, T_EXTERN as u8, 0,
    0, 0, 0, 0, 0, T_LOOP as u8, 0, 0,
    0, 0, 0, 0, 0, 0, 0, T_TU16 as u8,
    0, 0, 0, T_LET as u8, 0, 0, 0, T_SELF as u8,
    0, 0, T_BREAK as u8, 0, T_EXPORT as u8, 0, 0, 0,
    T_DEFER as u8, T_CONTINUE as u8, 0, 0, 0, 0, 0, 0,
    T_GUARD as u8, 0, 0, 0, T_FN as u8, T_NULLLIT as u8, 0, T_CONST as u8,
    T_RETURN as u8, T_TI32 as u8, T_TI64 as u8, 0, 0, 0, 0, 0,
    T_IF as u8, 0, 0, 0, 0, 0, 0, 0,
    T_FALSE as u8, 0, 0, T_WHILE as u8, T_IMPORT as u8, 0, T_TU32 as u8, T_TU64 as u8,
];
// Classes in lex_tokens are space, newline, identifier, punctuation,
// operator, digit, slash and the remaining bytes, in that order.
let LEX_CLASS: u8[256] = [
    7, 7, 7, 7, 7, 7, 7, 7, 7, 0, 1, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    0, 4, 7, 7, 7, 4, 4, 7, 3, 3, 4, 4, 3, 4, 4, 6,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 3, 4, 4, 4, 3,
    7, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 7, 3, 4, 2,
    7, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 4, 3, 3, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
];

// 2 starts an identifier, 1 is a digit, and both can continue a name.
let LEX_IDENT: u8[256] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0,
    0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 0, 0, 0, 0, 2,
    0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
];
// The high bit marks punctuation that can start a longer operator.
let LEX_PUNCT: u8[256] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 175, 0, 0, 0, 153, 177, 0, 5, 6, 151, 149, 11, 150, 144, 152,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 141, 12, 167, 164, 168, 14,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 7, 0, 8, 179, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 9, 178, 10, 48, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
];
let LEX_OP_EQUAL: u8[256] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 38, 0, 0, 0, 30, 31, 0, 0, 0, 28, 26, 0, 27, 18, 29,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 41, 37, 42, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 33, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 32, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
];
let LEX_OP_REPEAT: u8[256] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 52, 0, 0, 0, 0, 34, 0, 35, 17, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 15, 0, 43, 0, 44, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 53, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
];

inline fn lex_digit(c: u8) -> bool { return c >= '0' && c <= '9'; }
fn lex_hex(c: u8) -> i64 {
    if lex_digit(c) { return c as i64 - 48; }
    if c >= 'a' && c <= 'f' { return c as i64 - 87; }
    if c >= 'A' && c <= 'F' { return c as i64 - 55; }
    return -1;
}

// skeleton: a library source whose top-level function bodies are skipped; braces,
// parens, declaration and pending track the declaration that owns the next body.
struct LexCursor { source: i64, at: i64, end: i64, line: i64 = 1,
                   skeleton: bool = false, braces: i64 = 0, parens: i64 = 0,
                   declaration: bool = true, pending: bool = false, intern_names: bool = true }
inline fn lex_peek(p: Program&, l: LexCursor&, ahead: i64 = 0) -> u8 {
    if l.at + ahead >= l.end { return 0; }
    return p.text[l.at + ahead];
}
inline fn lex_take(p: Program&, l: LexCursor&) -> u8 {
    let c = lex_peek(p, l);
    if l.at < l.end {
        l.at++;
        if c == '\n' { l.line++; }
    }
    return c;
}
fn lex_escape(p: Program&, l: LexCursor&, token: i64) -> i64 {
    if l.at >= l.end || lex_peek(p, l) == 10 {
        diagnose(p, token, "unterminated literal"); return -1;
    }
    let c = lex_take(p, l);
    if c != '\\' { return c as i64; }
    let e = lex_take(p, l);
    if e == 'n' { return 10; }
    if e == 'r' { return 13; }
    if e == 't' { return 9; }
    if e == '0' { return 0; }
    if e == '\\' || e == '"' || e == '\'' { return e as i64; }
    if e == 0 { diagnose(p, token, "unterminated literal"); return -1; }
    if e == 'x' {
        let a = lex_hex(lex_peek(p, l));
        let b = lex_hex(lex_peek(p, l, 1));
        if a >= 0 && b >= 0 { lex_take(p, l); lex_take(p, l); }
        if a >= 0 && b >= 0 { return a * 16 + b; }
        diagnose(p, token, "hexadecimal escape requires two digits");
        return 0;
    }
    diagnose(p, token, "unknown escape sequence");
    return e as i64;
}

// An underscore in a number separates two digits of its radix: 1_000, 0xFF_AA.
fn lex_separator(p: Program&, l: LexCursor&, token: i64, radix: i64) {
    let before = lex_hex(p.text[l.at - 1]); let after = lex_hex(lex_peek(p, l, 1));
    if before < 0 || before >= radix || after < 0 || after >= radix { diagnose(p, token, "invalid numeric separator"); }
    lex_take(p, l);
}

fn lex_source(p: Program&, source_id: i64, skeleton: bool = false, intern_names: bool = true) {
    if source_id < 0 || source_id >= p.sources.len { diagnose_at(p, 0, 0, 0, "invalid source ID"); return; }
    let source = p.sources[source_id];
    var l = LexCursor { source: source_id, at: source.text_start, end: source.text_start + source.text_len, skeleton: skeleton, intern_names: intern_names };
    p.sources[source_id].token_start = p.tokens.len;
    if lex_peek(p, l) == 239 && lex_peek(p, l, 1) == 187 && lex_peek(p, l, 2) == 191 {
        l.at += 3;
    }
    lex_tokens(p, l);
    p.sources[source_id].token_end = p.tokens.len;
}

// The offset of the brace closing a body whose text starts at `at`, or -1. Strings,
// characters and comments follow the token rules, so their braces do not count.
fn lex_skip_body(raw: const u8[:], start: i64, line: i64&) -> i64 {
    let end = raw.len; var depth = 1; var at = start; var lines = 0;
    while at < end {
        let c = raw[at];
        if c == '\r' && !(at + 1 < end && raw[at + 1] == '\n') { return -1; }
        if c == '\n' { lines++; at++; }
        else if c == '{' { depth++; at++; }
        else if c == '}' { depth--; if depth == 0 { line += lines; return at; } at++; }
        else if c == '/' && at + 1 < end && raw[at + 1] == '/' {
            while at < end && raw[at] != '\n' && raw[at] != '\r' { at++; }
        } else if c == '/' && at + 1 < end && raw[at + 1] == '*' {
            var nested = 1; at += 2;
            while at < end && nested > 0 {
                if raw[at] == '\n' { lines++; }
                if raw[at] == '\r' && !(at + 1 < end && raw[at + 1] == '\n') { return -1; }
                if raw[at] == '/' && at + 1 < end && raw[at + 1] == '*' { nested++; at += 2; }
                else if raw[at] == '*' && at + 1 < end && raw[at + 1] == '/' { nested--; at += 2; }
                else { at++; }
            }
            if nested != 0 { return -1; }
        } else if c == '"' && at + 2 < end && raw[at + 1] == '"' && raw[at + 2] == '"' {
            at += 3;
            while at + 2 < end && !(raw[at] == '"' && raw[at + 1] == '"' && raw[at + 2] == '"') {
                if raw[at] == '\n' { lines++; }
                at++;
            }
            if at + 2 >= end { return -1; }
            at += 3;
        } else if c == '"' || c == '\'' {
            at++;
            while at < end && raw[at] != c && raw[at] != '\n' {
                if raw[at] == '\\' {
                    if at + 1 < end && raw[at + 1] == '\n' { lines++; }
                    at += 2;
                } else { at++; }
            }
            if at >= end || raw[at] != c { return -1; }
            at++;
        } else { at++; }
    }
    return -1;
}

// Follows top-level declarations of a library source. The first brace outside
// parentheses after a declaration's fn keyword opens its body, which is skipped.
recursive fn lex_skeleton(p: Program&, l: LexCursor&, token: i64) {
    let kind = p.tokens[token].kind;
    if kind == T_LCURLY {
        if l.braces == 0 && l.parens == 0 && l.pending {
            l.pending = false;
            let close = lex_skip_body(p.text[..l.end], l.at, l.line);
            if close >= 0 {
                p.tokens[token].kind = T_LAZY_BODY as u8; p.tokens[token].integer = close;
                l.at = close;
            }
        }
        l.braces++; l.declaration = false; return;
    }
    if kind == T_RCURLY {
        if l.braces > 0 { l.braces--; }
        if l.braces == 0 && l.parens == 0 { l.declaration = true; l.pending = false; }
        return;
    }
    if l.braces > 0 { return; }
    if kind == T_LPAREN || kind == T_LBRACKET { l.parens++; l.declaration = false; }
    else if kind == T_RPAREN || kind == T_RBRACKET { if l.parens > 0 { l.parens--; } }
    else if kind == T_SEMI { if l.parens == 0 { l.declaration = true; l.pending = false; } }
    else if kind == T_ASSIGN { if l.parens == 0 { l.pending = false; } l.declaration = false; }
    else if kind == T_FN || kind == T_THREADFN {
        if l.declaration && l.parens == 0 { l.pending = true; }
        l.declaration = false;
    } else if kind == T_EXPORT || kind == T_EXTERN || kind == T_SIMD || kind == T_RECURSIVE || kind == T_STRLIT { }
    else if kind == T_IDENT && (p.tokens[token].flags & 0x7f) >= CTX_INLINE && (p.tokens[token].flags & 0x7f) <= CTX_CORO { }
    else { l.declaration = false; }
}

// Past a lone CR, line numbers diverge from editors; emit a fatal EOF marker
// (flags=1) so parser recovery stops without secondary errors (upstream #410).
recursive fn lex_bare_cr(p: Program&, l: LexCursor&, at: i64) {
    let t = p.tokens.len;
    let lib_fl: u8 = if l.source >= 0 && l.source < p.sources.len && p.sources[l.source].library { TOK_LIB } else { 0 };
    p.tokens.push(Token { start: at as i32, end: (at + 1) as i32, line: l.line as i32,
        source: l.source as u16, kind: T_EOF as u8, flags: 1 | lib_fl });
    diagnose(p, t, "a carriage return without a line feed after it: line endings are LF or CRLF");
    l.at = l.end;
}

recursive fn lex_block_comment(p: Program&, l: LexCursor&, raw_len: i64, source_u16: u16) -> bool {
    let start = l.at;
    lex_take(p, l); lex_take(p, l);
    var depth = 1;
    while l.at < raw_len && depth > 0 {
        if lex_peek(p, l) == '\r' && lex_peek(p, l, 1) != '\n' {
            lex_bare_cr(p, l, l.at); return false;
        } else if lex_peek(p, l) == '/' && lex_peek(p, l, 1) == '*' {
            lex_take(p, l); lex_take(p, l); depth += 1;
        } else if lex_peek(p, l) == '*' && lex_peek(p, l, 1) == '/' {
            lex_take(p, l); lex_take(p, l); depth -= 1;
        } else { lex_take(p, l); }
    }
    if depth != 0 {
        let t = p.tokens.len;
        let lib_fl: u8 = if l.source >= 0 && l.source < p.sources.len && p.sources[l.source].library { TOK_LIB } else { 0 };
        p.tokens.push(Token { start: start as i32, end: l.at as i32, line: l.line as i32,
            source: source_u16, kind: T_EOF as u8, flags: lib_fl });
        diagnose(p, t, "unterminated /* comment");
    }
    return true;
}

recursive fn lex_slow_token(p: Program&, l: LexCursor&, c: u8, cls: u8, source_u16: u16, skeleton: bool) {
    let lib_fl: u8 = if l.source >= 0 && l.source < p.sources.len && p.sources[l.source].library { TOK_LIB } else { 0 };
    var t = Token { start: l.at as i32, end: l.at as i32, line: l.line as i32,
        source: source_u16, kind: T_EOF as u8, flags: lib_fl };
    let token_id = p.tokens.len;
    p.tokens.push(t);
    if c == 0 {
        lex_take(p, l);
        diagnose(p, token_id, "NUL byte is not valid source text");
        t.kind = T_INVALID as u8;
    } else if cls == 5 {
        var radix: i64 = 10;
        if c == '0' && (lex_peek(p, l, 1) == 'x' || lex_peek(p, l, 1) == 'X') {
            radix = 16; lex_take(p, l); lex_take(p, l);
        }
        let digits_start = l.at;
        var bits: u64 = 0;
        var overflow = false;
        loop {
            if lex_peek(p, l) == '_' { lex_separator(p, l, token_id, radix); continue; }
            let d = lex_hex(lex_peek(p, l));
            if d < 0 || d >= radix { break; }
            if bits > (0xffffffffffffffff - d as u64) / radix as u64 { overflow = true; }
            bits = bits * radix as u64 + d as u64;
            lex_take(p, l);
        }
        if digits_start == l.at { diagnose(p, token_id, "expected digits in number"); }
        t.kind = T_INTLIT as u8;
        t.integer = bits as! i64;
        if bits > 0x7fffffffffffffff { t.flags = 1; }
        var floating = false;
        if lex_peek(p, l) == '.' && lex_hex(lex_peek(p, l, 1)) >= 0 && lex_hex(lex_peek(p, l, 1)) < radix {
            floating = true; lex_take(p, l);
            loop {
                if lex_peek(p, l) == '_' { lex_separator(p, l, token_id, radix); continue; }
                let d = lex_hex(lex_peek(p, l));
                if d < 0 || d >= radix { break; }
                lex_take(p, l);
            }
        }
        let e = lex_peek(p, l);
        let after = lex_peek(p, l, 1);
        let after_sign = lex_peek(p, l, 2);
        var exponent = (e == 'e' || e == 'E') &&
            (lex_digit(after) || (after == '+' || after == '-') && lex_digit(after_sign));
        if radix == 16 { exponent = e == 'p' || e == 'P'; }
        if exponent {
            floating = true; lex_take(p, l);
            if lex_peek(p, l) == '-' { lex_take(p, l); }
            else if lex_peek(p, l) == '+' { lex_take(p, l); }
            if !lex_digit(lex_peek(p, l)) { diagnose(p, token_id, "expected exponent digits"); }
            while lex_digit(lex_peek(p, l)) || lex_peek(p, l) == '_' {
                if lex_peek(p, l) == '_' { lex_separator(p, l, token_id, 10); } else { lex_take(p, l); }
            }
        } else if radix == 16 && floating { diagnose(p, token_id, "hexadecimal float requires a binary exponent"); }
        if floating {
            t.kind = T_FLTLIT as u8;
            set_token_float(t, lex_float(p.text[t.start..l.at], radix));
        }
        else if overflow { diagnose(p, token_id, "integer literal exceeds u64"); }
    } else {
        let quote = lex_take(p, l);
        t.text_start = p.text.len as i32;
        t.kind = T_STRLIT as u8;
        if quote == '\'' {
            let value = lex_escape(p, l, token_id);
            t.kind = T_INTLIT as u8;
            if value >= 0 { t.integer = value; }
            if lex_peek(p, l) == '\'' { lex_take(p, l); }
            else {
                diagnose(p, token_id, "expected closing ' of character literal");
                while l.at < l.end && lex_peek(p, l) != 10 && lex_peek(p, l) != '\'' { lex_take(p, l); }
                if lex_peek(p, l) == '\'' { lex_take(p, l); }
            }
        } else if lex_peek(p, l) == '"' && lex_peek(p, l, 1) == '"' {
            lex_take(p, l); lex_take(p, l);
            lex_raw_string(p, l, token_id, t);
        } else {
            while l.at < l.end && lex_peek(p, l) != '"' && lex_peek(p, l) != 10 {
                let value = lex_escape(p, l, token_id);
                if value < 0 { break; }
                p.text.push(value as u8);
            }
            if lex_peek(p, l) == '"' { lex_take(p, l); }
            else { diagnose(p, token_id, "unterminated string literal"); }
        }
        t.text_len = (p.text.len - t.text_start) as i32;
    }
    t.end = l.at as i32;
    p.tokens[token_id] = t;
    if skeleton { lex_skeleton(p, l, token_id); }
}

fn lex_tokens_skeleton(p: Program&, start_cur: LexCursor, lib_flag: u8) {
    var l = start_cur;
    var short_names: u64[128] = [0; 128];
    let source_id = l.source;
    let source_u16 = source_id as u16;
    let intern = l.intern_names;
    let tokens: Token[>..]& = p.tokens;
    let raw: const u8[:] = p.text[..l.end];
    let raw_len: u64 = raw.len as u64;
    if l.at < 0 { return; }
    var at: u64 = l.at as u64;
    var line = l.line;
    var id_slots: const IdentHashSlot[:] = p.idents.slots;
    var id_entries: const IdentEntry[:] = p.idents.entries;
    loop {
        if at < raw_len && raw[at] == ' ' { at += 1; }
        if at >= raw_len {
            tokens.push(Token { start: at as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_EOF as u8, flags: lib_flag });
            return;
        }
        let c = raw[at];
        let cls = LEX_CLASS[c];
        if cls == 0 {
            at += 1;
            while at < raw_len { let d = raw[at]; if d != ' ' && d != '\t' { break; } at += 1; }
            continue;
        }
        if cls == 1 { at += 1; line += 1; continue; }
        if cls == 3 {
            let start = at; at += 1;
            let token_id = tokens.len;
            tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: LEX_PUNCT[c], flags: lib_flag });
            l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
            continue;
        }
        if cls == 2 {
            let start = at;
            var packed: u64 = c as u64;
            at += 1;
            var shift: u64 = 8;
            while at < raw_len {
                let d = raw[at];
                if LEX_IDENT[d] == 0 { break; }
                if shift < 64 { packed |= (d as u64) << shift; shift += 8; at += 1; }
                else { break; }
            }
            var kw = T_IDENT;
            var h: u32 = 0;
            var meta: u64 = 0;
            if at < raw_len && LEX_IDENT[raw[at]] != 0 {
                let prod = packed * LEX_KW8_MUL;
                var hash = ((prod >> 32) ^ (prod >> 48)) as! u32;
                while at < raw_len {
                    let d = raw[at];
                    if LEX_IDENT[d] == 0 { break; }
                    hash = (hash ^ (d as u32)) * 16777619;
                    at += 1;
                }
                let length = (at - start) as i64;
                if length == 9 {
                    if c == 'r' && same_bytes(raw[start as i64..at as i64], "recursive") { kw = T_RECURSIVE; }
                    else if c == 'n' && same_bytes(raw[start as i64..at as i64], "namespace") { kw = T_NAMESPACE; }
                    else if c == 't' && same_bytes(raw[start as i64..at as i64], "thread_fn") { kw = T_THREADFN; }
                }
                if kw == T_IDENT {
                    h = hash;
                    if intern {
                        if id_slots.len > 0 {
                            let mask = id_slots.len - 1;
                            let long_key: u64 = ((1 as u64) << 63) | (((length as u64) & 0x7fffffff) << 32) | (h as u64);
                            var slot = (h as i64) & mask;
                            loop {
                                let hs: const IdentHashSlot& = id_slots[slot];
                                if hs.meta == 0 { break; }
                                if hs.packed == long_key {
                                    let id = (hs.meta & 0xffffffff) as i64;
                                    if id > 0 && id <= id_entries.len {
                                        let rs = id_entries[id - 1].start as i64;
                                        if rs >= 0 && rs + length <= raw.len && same_bytes(raw[rs..rs + length], raw[start as i64..at as i64]) {
                                            meta = hs.meta; break;
                                        }
                                    }
                                }
                                slot = (slot + 1) & mask;
                            }
                        }
                        if meta == 0 {
                            meta = intern_ident_long(p, start as i64, length, h);
                            id_slots = p.idents.slots; id_entries = p.idents.entries;
                        }
                    } else { meta = (ident_classify_ctx(raw[start as i64..at as i64]) as u64) << 32; }
                }
            } else {
                let length = (at - start) as i64;
                if length == 1 {
                    let prod = packed * LEX_KW8_MUL;
                    h = ((prod >> 32) ^ (prod >> 48)) as! u32;
                    if intern {
                        let ci = (c as i64) & 127;
                        meta = short_names[ci];
                        if meta == 0 {
                            meta = intern_ident_short(p, start as i64, 1, packed, h);
                            short_names[ci] = meta;
                            id_slots = p.idents.slots; id_entries = p.idents.entries;
                        }
                    } else if c == '_' { meta = (CTX_UNDERSCORE as u64) << 32; }
                } else {
                    let prod = packed * LEX_KW8_MUL;
                    let kslot = ((prod >> 57) as i64) & 127;
                    if LEX_KW8_PACKED[kslot] == packed {
                        kw = LEX_KW8_KIND[kslot] as i64;
                    } else {
                        h = ((prod >> 32) ^ (prod >> 48)) as! u32;
                        if intern {
                            if id_slots.len > 0 {
                                let mask = id_slots.len - 1;
                                var slot = (h as i64) & mask;
                                loop {
                                    let hs: const IdentHashSlot& = id_slots[slot];
                                    if hs.packed == packed { meta = hs.meta; break; }
                                    if hs.meta == 0 { break; }
                                    slot = (slot + 1) & mask;
                                }
                            }
                            if meta == 0 {
                                meta = intern_ident_short(p, start as i64, length, packed, h);
                                id_slots = p.idents.slots; id_entries = p.idents.entries;
                            }
                        } else {
                            meta = (ident_classify_ctx(raw[start as i64..at as i64]) as u64) << 32;
                        }
                    }
                }
            }
            let token_id = tokens.len;
            tokens.push(Token {
                integer: h as i64, start: start as i32, end: at as i32,
                text_start: (meta & 0xffffffff) as i32, line: line as i32,
                source: source_u16, kind: kw as u8, flags: ((meta >> 32) as u8) | lib_flag,
            });
            l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
            continue;
        }
        if cls == 4 {
            let start = at;
            let single = (LEX_PUNCT[c] as i64) - 128;
            at += 1;
            var kind = single;
            if at < raw_len {
                let d = raw[at];
                var k2: i64 = 0;
                if d == '=' { k2 = LEX_OP_EQUAL[c]; }
                else if d == c { k2 = LEX_OP_REPEAT[c]; }
                else if d == '>' && c == '-' { k2 = T_ARROW; }
                else if d == '>' && c == '=' { k2 = T_FATARROW; }
                let at1 = at + 1;
                if at1 < raw_len && (k2 == T_DOTASSIGN || k2 == T_SHL || k2 == T_SHR || c == '.' && d == '!') && raw[at1] == '=' {
                    at += 2;
                    if k2 == T_SHL { kind = T_SHLEQ; }
                    else if k2 == T_SHR { kind = T_SHREQ; }
                    else if k2 == T_DOTASSIGN { kind = T_DOTEQ; }
                    else { kind = T_DOTNEQ; }
                } else if k2 != 0 {
                    at += 1; kind = k2;
                }
            }
            let token_id = tokens.len;
            tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: kind as u8, flags: lib_flag });
            l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
            continue;
        }
        if cls == 5 {
            let start = at;
            var nat: u64 = start + 1;
            var bits: u64 = (c - 48) as u64;
            var simple = !(c == '0' && nat < raw_len && (raw[nat] == 'x' || raw[nat] == 'X'));
            if simple {
                while nat < raw_len {
                    let d = raw[nat];
                    if d >= '0' && d <= '9' {
                        if nat - start >= 18 { simple = false; break; }
                        bits = bits * 10 + (d - 48) as u64;
                        nat += 1;
                    } else if d == '_' || d == 'e' || d == 'E' || d == '.' && nat + 1 < raw_len && raw[nat + 1] >= '0' && raw[nat + 1] <= '9' {
                        simple = false; break;
                    } else {
                        break;
                    }
                }
            }
            if simple {
                at = nat;
                let token_id = tokens.len;
                tokens.push(Token { integer: bits as! i64, start: start as i32, end: at as i32,
                    line: line as i32, source: source_u16, kind: T_INTLIT as u8, flags: lib_flag });
                l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
                continue;
            }
        }
        if cls == 6 {
            let at1 = at + 1;
            if at1 < raw_len {
                let d = raw[at1];
                if d == '/' {
                    at += 2;
                    while at < raw_len && raw[at] != '\n' && raw[at] != '\r' { at += 1; }
                    continue;
                }
                if d == '*' {
                    l.at = at as i64; l.line = line;
                    if !lex_block_comment(p, l, raw_len as i64, source_u16) { return; }
                    at = l.at as u64; line = l.line;
                    continue;
                }
                if d == '=' {
                    let start = at; at += 2;
                    let token_id = tokens.len;
                    tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                        source: source_u16, kind: T_DIVEQ as u8, flags: lib_flag });
                    l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
                    continue;
                }
            }
            let start = at; at += 1;
            let token_id = tokens.len;
            tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_DIV as u8, flags: lib_flag });
            l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
            continue;
        }
        if c == '\r' {
            let at1 = at + 1;
            if at1 >= raw_len || raw[at1] != '\n' {
                l.at = at as i64; l.line = line; lex_bare_cr(p, l, at as i64); return;
            }
            at += 1; continue;
        }
        if c == '"' {
            let at1 = at + 1; let at2 = at + 2;
            if !(at2 < raw_len && raw[at1] == '"' && raw[at2] == '"') {
                let start = at; var nat: u64 = at1;
                while nat < raw_len {
                    let d = raw[nat];
                    if d == '"' || d == '\\' || d == '\n' || d == '\r' { break; }
                    nat += 1;
                }
                if nat < raw_len && raw[nat] == '"' {
                    at = nat + 1;
                    let token_id = tokens.len;
                    tokens.push(Token { start: start as i32, end: at as i32,
                        text_start: (start + 1) as i32, text_len: (nat - start - 1) as i32,
                        line: line as i32, source: source_u16, kind: T_STRLIT as u8, flags: lib_flag });
                    l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
                    continue;
                }
            }
        }
        if c == '\'' {
            let at1 = at + 1; let at2 = at + 2;
            if at2 < raw_len && raw[at1] != '\\' && raw[at1] != '\n' && raw[at2] == '\'' {
                let start = at; let val = raw[at1] as i64; at += 3;
                let token_id = tokens.len;
                tokens.push(Token {
                    integer: val, start: start as i32, end: at as i32,
                    line: line as i32, source: source_u16, kind: T_INTLIT as u8, flags: lib_flag,
                });
                l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
                continue;
            }
        }
        if c != 0 && cls != 5 && c != '"' && c != '\'' {
            let start = at; at += 1;
            let token_id = tokens.len;
            tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_INVALID as u8, flags: lib_flag });
            diagnose(p, token_id, "illegal character in source text");
            l.at = at as i64; l.line = line; lex_skeleton(p, l, token_id); at = l.at as u64; line = l.line;
            continue;
        }
        l.at = at as i64; l.line = line;
        lex_slow_token(p, l, c, cls, source_u16, true);
        at = l.at as u64; line = l.line;
    }
}

// Lexes l's range, then appends its end-of-file token.
fn lex_tokens(p: Program&, start_cur: LexCursor) {
    let source_id = start_cur.source;
    let lib_flag: u8 = if source_id >= 0 && source_id < p.sources.len && p.sources[source_id].library { TOK_LIB } else { 0 };
    if start_cur.skeleton { lex_tokens_skeleton(p, start_cur, lib_flag); return; }
    var l = start_cur;
    // The intern number and contextual tag survive every table growth.
    // A one-byte name can index this per-source cache directly.
    var short_names: u64[128] = [0; 128];
    var tbuf: Token[64] = [Token {}; 64];
    var tn: i64 = 0;
    let source_u16 = source_id as u16;
    let intern = l.intern_names;
    let tokens: Token[>..]& = p.tokens;
    let raw: const u8[:] = p.text[..l.end];
    let raw_len: u64 = raw.len as u64;
    if l.at < 0 { return; }
    var at: u64 = l.at as u64;
    var line = l.line;
    var id_slots: const IdentHashSlot[:] = p.idents.slots;
    var id_entries: const IdentEntry[:] = p.idents.entries;
    loop {
        // Skip a single space between adjacent tokens in this iteration.
        if at < raw_len && raw[at] == ' ' { at += 1; }
        if at >= raw_len {
            if tn > 0 { tokens.append(tbuf[..tn]); tn = 0; }
            tokens.push(Token { start: at as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_EOF as u8, flags: lib_flag });
            return;
        }
        let c = raw[at];
        let cls = LEX_CLASS[c];
        if cls == 0 {
            at += 1;
            while at < raw_len { let d = raw[at]; if d != ' ' && d != '\t' { break; } at += 1; }
            continue;
        }
        if cls == 1 { at += 1; line += 1; continue; }
        if cls == 3 {
            let start = at;
            at += 1;
            if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
            tbuf[tn] = Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: LEX_PUNCT[c], flags: lib_flag };
            tn += 1;
            continue;
        }
        if cls == 2 {
            let start = at;
            var packed: u64 = c as u64;
            at += 1;
            var shift: u64 = 8;
            while at < raw_len {
                let d = raw[at];
                if LEX_IDENT[d] == 0 { break; }
                if shift < 64 { packed |= (d as u64) << shift; shift += 8; at += 1; }
                else { break; }
            }
            var kw = T_IDENT;
            var h: u32 = 0;
            var meta: u64 = 0;
            if at < raw_len && LEX_IDENT[raw[at]] != 0 {
                let prod = packed * LEX_KW8_MUL;
                var hash = ((prod >> 32) ^ (prod >> 48)) as! u32;
                while at < raw_len {
                    let d = raw[at];
                    if LEX_IDENT[d] == 0 { break; }
                    hash = (hash ^ (d as u32)) * 16777619;
                    at += 1;
                }
                let length = (at - start) as i64;
                if length == 9 {
                    if c == 'r' && same_bytes(raw[start as i64..at as i64], "recursive") { kw = T_RECURSIVE; }
                    else if c == 'n' && same_bytes(raw[start as i64..at as i64], "namespace") { kw = T_NAMESPACE; }
                    else if c == 't' && same_bytes(raw[start as i64..at as i64], "thread_fn") { kw = T_THREADFN; }
                }
                if kw == T_IDENT {
                    h = hash;
                    if intern {
                        if id_slots.len > 0 {
                            let mask = id_slots.len - 1;
                            let long_key: u64 = ((1 as u64) << 63) | (((length as u64) & 0x7fffffff) << 32) | (h as u64);
                            var slot = (h as i64) & mask;
                            loop {
                                let hs: const IdentHashSlot& = id_slots[slot];
                                if hs.meta == 0 { break; }
                                if hs.packed == long_key {
                                    let id = (hs.meta & 0xffffffff) as i64;
                                    if id > 0 && id <= id_entries.len {
                                        let rs = id_entries[id - 1].start as i64;
                                        if rs >= 0 && rs + length <= raw.len && same_bytes(raw[rs..rs + length], raw[start as i64..at as i64]) {
                                            meta = hs.meta; break;
                                        }
                                    }
                                }
                                slot = (slot + 1) & mask;
                            }
                        }
                        if meta == 0 {
                            meta = intern_ident_long(p, start as i64, length, h);
                            id_slots = p.idents.slots; id_entries = p.idents.entries;
                        }
                    } else { meta = (ident_classify_ctx(raw[start as i64..at as i64]) as u64) << 32; }
                }
            } else {
                let length = (at - start) as i64;
                if length == 1 {
                    let prod = packed * LEX_KW8_MUL;
                    h = ((prod >> 32) ^ (prod >> 48)) as! u32;
                    if intern {
                        let ci = (c as i64) & 127;
                        meta = short_names[ci];
                        if meta == 0 {
                            meta = intern_ident_short(p, start as i64, 1, packed, h);
                            short_names[ci] = meta;
                            id_slots = p.idents.slots; id_entries = p.idents.entries;
                        }
                    } else if c == '_' { meta = (CTX_UNDERSCORE as u64) << 32; }
                } else {
                    let prod = packed * LEX_KW8_MUL;
                    let kslot = ((prod >> 57) as i64) & 127;
                    if LEX_KW8_PACKED[kslot] == packed {
                        kw = LEX_KW8_KIND[kslot] as i64;
                    } else {
                        h = ((prod >> 32) ^ (prod >> 48)) as! u32;
                        if intern {
                            if id_slots.len > 0 {
                                let mask = id_slots.len - 1;
                                var slot = (h as i64) & mask;
                                loop {
                                    let hs: const IdentHashSlot& = id_slots[slot];
                                    if hs.packed == packed { meta = hs.meta; break; }
                                    if hs.meta == 0 { break; }
                                    slot = (slot + 1) & mask;
                                }
                            }
                            if meta == 0 {
                                meta = intern_ident_short(p, start as i64, length, packed, h);
                                id_slots = p.idents.slots; id_entries = p.idents.entries;
                            }
                        } else {
                            meta = (ident_classify_ctx(raw[start as i64..at as i64]) as u64) << 32;
                        }
                    }
                }
            }
            if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
            tbuf[tn] = Token {
                integer: h as i64, start: start as i32, end: at as i32,
                text_start: (meta & 0xffffffff) as i32, line: line as i32,
                source: source_u16, kind: kw as u8, flags: ((meta >> 32) as u8) | lib_flag,
            };
            tn += 1;
            continue;
        }
        if cls == 4 {
            let start = at;
            let single = (LEX_PUNCT[c] as i64) - 128;
            at += 1;
            var kind = single;
            if at < raw_len {
                let d = raw[at];
                var k2: i64 = 0;
                if d == '=' { k2 = LEX_OP_EQUAL[c]; }
                else if d == c { k2 = LEX_OP_REPEAT[c]; }
                else if d == '>' && c == '-' { k2 = T_ARROW; }
                else if d == '>' && c == '=' { k2 = T_FATARROW; }
                let at1 = at + 1;
                if at1 < raw_len && (k2 == T_DOTASSIGN || k2 == T_SHL || k2 == T_SHR || c == '.' && d == '!') && raw[at1] == '=' {
                    at += 2;
                    if k2 == T_SHL { kind = T_SHLEQ; }
                    else if k2 == T_SHR { kind = T_SHREQ; }
                    else if k2 == T_DOTASSIGN { kind = T_DOTEQ; }
                    else { kind = T_DOTNEQ; }
                } else if k2 != 0 {
                    at += 1; kind = k2;
                }
            }
            if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
            tbuf[tn] = Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: kind as u8, flags: lib_flag };
            tn += 1;
            continue;
        }
        if cls == 5 {
            let start = at;
            var nat: u64 = start + 1;
            var bits: u64 = (c - 48) as u64;
            var simple = !(c == '0' && nat < raw_len && (raw[nat] == 'x' || raw[nat] == 'X'));
            if simple {
                while nat < raw_len {
                    let d = raw[nat];
                    if d >= '0' && d <= '9' {
                        if nat - start >= 18 { simple = false; break; }
                        bits = bits * 10 + (d - 48) as u64;
                        nat += 1;
                    } else if d == '_' || d == 'e' || d == 'E' || d == '.' && nat + 1 < raw_len && raw[nat + 1] >= '0' && raw[nat + 1] <= '9' {
                        simple = false; break;
                    } else {
                        break;
                    }
                }
            }
            if simple {
                at = nat;
                if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
                tbuf[tn] = Token { integer: bits as! i64, start: start as i32, end: at as i32,
                    line: line as i32, source: source_u16, kind: T_INTLIT as u8, flags: lib_flag };
                tn += 1;
                continue;
            }
        }
        if cls == 6 {
            let at1 = at + 1;
            if at1 < raw_len {
                let d = raw[at1];
                if d == '/' {
                    at += 2;
                    while at < raw_len && raw[at] != '\n' && raw[at] != '\r' { at += 1; }
                    continue;
                }
                if d == '*' {
                    l.at = at as i64; l.line = line;
                    if !lex_block_comment(p, l, raw_len as i64, source_u16) {
                        if tn > 0 { tokens.append(tbuf[..tn]); tn = 0; }
                        return;
                    }
                    at = l.at as u64; line = l.line;
                    continue;
                }
                if d == '=' {
                    let start = at; at += 2;
                    if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
                    tbuf[tn] = Token { start: start as i32, end: at as i32, line: line as i32,
                        source: source_u16, kind: T_DIVEQ as u8, flags: lib_flag };
                    tn += 1;
                    continue;
                }
            }
            let start = at; at += 1;
            if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
            tbuf[tn] = Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_DIV as u8, flags: lib_flag };
            tn += 1;
            continue;
        }
        if c == '\r' {
            let at1 = at + 1;
            if at1 >= raw_len || raw[at1] != '\n' {
                if tn > 0 { tokens.append(tbuf[..tn]); tn = 0; }
                l.at = at as i64; l.line = line; lex_bare_cr(p, l, at as i64); return;
            }
            at += 1; continue;
        }
        if c == '"' {
            let at1 = at + 1; let at2 = at + 2;
            if !(at2 < raw_len && raw[at1] == '"' && raw[at2] == '"') {
                let start = at; var nat: u64 = at1;
                while nat < raw_len {
                    let d = raw[nat];
                    if d == '"' || d == '\\' || d == '\n' || d == '\r' { break; }
                    nat += 1;
                }
                if nat < raw_len && raw[nat] == '"' {
                    at = nat + 1;
                    if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
                    tbuf[tn] = Token { start: start as i32, end: at as i32,
                        text_start: (start + 1) as i32, text_len: (nat - start - 1) as i32,
                        line: line as i32, source: source_u16, kind: T_STRLIT as u8, flags: lib_flag };
                    tn += 1;
                    continue;
                }
            }
        }
        if c == '\'' {
            let at1 = at + 1; let at2 = at + 2;
            if at2 < raw_len && raw[at1] != '\\' && raw[at1] != '\n' && raw[at2] == '\'' {
                let start = at;
                let val = raw[at1] as i64;
                at += 3;
                if tn >= 64 { tokens.append(tbuf[..]); tn = 0; }
                tbuf[tn] = Token {
                    integer: val, start: start as i32, end: at as i32,
                    line: line as i32, source: source_u16, kind: T_INTLIT as u8, flags: lib_flag,
                };
                tn += 1;
                continue;
            }
        }
        if tn > 0 { tokens.append(tbuf[..tn]); tn = 0; }
        if c != 0 && cls != 5 && c != '"' && c != '\'' {
            let start = at; at += 1;
            let token_id = tokens.len;
            tokens.push(Token { start: start as i32, end: at as i32, line: line as i32,
                source: source_u16, kind: T_INVALID as u8, flags: lib_flag });
            diagnose(p, token_id, "illegal character in source text");
            continue;
        }
        l.at = at as i64; l.line = line;
        lex_slow_token(p, l, c, cls, source_u16, false);
        at = l.at as u64; line = l.line;
    }
}

// The closing delimiter supplies the exact byte margin of a multiline string.
// Decode by offsets: appending decoded bytes may move the text table.
fn lex_raw_string(p: Program&, l: LexCursor&, token: i64, t: Token&) {
    let begin = l.at;
    var first = begin;
    while first < l.end && (p.text[first] == 32 || p.text[first] == 9 || p.text[first] == 13) { first++; }
    if first >= l.end || p.text[first] != 10 {
        while l.at < l.end {
            if lex_peek(p, l) == 34 && lex_peek(p, l, 1) == 34 && lex_peek(p, l, 2) == 34 {
                lex_take(p, l); lex_take(p, l); lex_take(p, l); return;
            }
            if lex_peek(p, l) == 10 {
                diagnose(p, token, "a multi-line string's text starts on the line after its opening delimiter");
            }
            p.text.push(lex_take(p, l));
        }
        diagnose(p, token, "unterminated triple-quoted string"); return;
    }
    first++;
    t.flags |= 2;
    var close = first;
    while close + 2 < l.end && !(p.text[close] == 34 && p.text[close + 1] == 34 && p.text[close + 2] == 34) { close++; }
    if close + 2 >= l.end {
        while l.at < l.end { lex_take(p, l); }
        diagnose(p, token, "unterminated triple-quoted string"); return;
    }
    var margin = close;
    while margin > first && p.text[margin - 1] != 10 { margin--; }
    for i in margin..close {
        if p.text[i] != 32 && p.text[i] != 9 {
            diagnose_at(p, l.source, i, i + 1, "only indentation may come before a multiline string's closing delimiter"); break;
        }
    }
    var line = first;
    while line < margin {
        var end = line;
        while end < margin && p.text[end] != 10 { end++; }
        var text_end = end;
        if text_end > line && p.text[text_end - 1] == 13 { text_end--; }
        if line != first { p.text.push(10); }
        var content = line;
        var matches = true;
        for i in margin..close {
            if content >= text_end || p.text[content] != p.text[i] { matches = false; break; }
            content++;
        }
        if matches {
            for i in content..text_end { p.text.push(p.text[i]); }
        } else {
            for i in line..text_end {
                if p.text[i] != 32 && p.text[i] != 9 {
                    diagnose_at(p, l.source, content, content + 1, "a multiline string line must start with the indentation of its closing delimiter"); break;
                }
            }
        }
        line = end + 1;
    }
    while l.at < close + 3 { lex_take(p, l); }
}

fn lex_float_integer(text: const u8[:]) -> i64 {
    let hex = text.len >= 2 && text[0] == '0' && (text[1] == 'x' || text[1] == 'X');
    let radix: i64 = if hex { 16 } else { 10 };
    var bits: u64 = 0;
    for at in (if hex { 2 } else { 0 })..text.len {
        let byte = text[at];
        if byte == '_' { continue; }
        let digit = lex_hex(byte);
        if digit < 0 || digit >= radix { break; }
        bits = bits * (radix as u64) + (digit as u64);
    }
    return bits as! i64;
}
fn lex_float(text: const u8[:], radix: i64) -> f64 {
    if radix == 10 {
        var has_sep = false;
        for byte in text { if byte == '_' { has_sep = true; break; } }
        if !has_sep { let v, _ = parse_flt(text); return v; }
        var clean: u8[>..] = [];
        for byte in text { if byte != '_' { clean.push(byte); } }
        let v, _ = parse_flt(clean);
        return v;
    }
    var at = 2; var sig: u64 = 0; var extra = 0; var sticky = false;
    var fraction = false; var fractional = 0;
    while at < text.len {
        let byte = text[at];
        if byte == '_' { at++; continue; }
        if byte == '.' { fraction = true; at++; continue; }
        let digit = lex_hex(byte); if digit < 0 || digit >= 16 { break; }
        if sig != 0 || digit != 0 {
            if sig <= 0x0fffffffffffffff { sig = (sig << 4) | (digit as u64); }
            else { extra += 4; if digit != 0 { sticky = true; } }
        }
        if fraction { fractional++; }
        at++;
    }
    if sig == 0 { return 0.0; }
    var exponent = 0;
    if at < text.len {
        at++; var negative = false;
        if at < text.len && (text[at] == '+' || text[at] == '-') { negative = text[at] == '-'; at++; }
        while at < text.len {
            if text[at] != '_' && exponent < 1000000 { exponent = exponent * 10 + (text[at] as i64) - 48; }
            at++;
        }
        if negative { exponent = -exponent; }
    }
    exponent += extra - fractional * 4;
    var bits = 0; var tmp = sig;
    while tmp != 0 { bits++; tmp >>= 1; }
    let bin_exp = (bits - 1) + exponent;
    if bin_exp > 1023 { var infinite = 1e308; infinite *= infinite; return infinite; }
    if bin_exp < -1075 { return 0.0; }
    var unit = bin_exp - 52; if unit < -1074 { unit = -1074; }
    let shift = unit - exponent;
    var rounded: u64 = 0;
    if shift <= 0 { rounded = sig << (-shift); }
    else {
        rounded = sig >> shift;
        let half = (sig >> (shift - 1)) & 1;
        let low = sig & (((1 as u64) << (shift - 1)) - 1);
        if half != 0 && (sticky || low != 0 || (rounded & 1) != 0) { rounded += 1; }
    }
    var value = rounded as f64;
    while unit > 0 { value *= 2.0; unit--; }
    while unit < 0 { value *= 0.5; unit++; }
    return value;
}
