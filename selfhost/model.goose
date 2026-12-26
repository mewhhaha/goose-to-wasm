// Shared tables for the Goose-written compiler. IDs remain valid as tables grow.
// Program is fixed: owners stay in the driver and each table is borrowed here.
import std;

let T_EOF: i64 = 0;
let T_IDENT: i64 = 1;
let T_INTLIT: i64 = 2;
let T_FLTLIT: i64 = 3;
let T_STRLIT: i64 = 4;
let T_LPAREN: i64 = 5;
let T_RPAREN: i64 = 6;
let T_LBRACKET: i64 = 7;
let T_RBRACKET: i64 = 8;
let T_LCURLY: i64 = 9;
let T_RCURLY: i64 = 10;
let T_COMMA: i64 = 11;
let T_SEMI: i64 = 12;
let T_COLON: i64 = 13;
let T_QUESTION: i64 = 14;
let T_COLONCOLON: i64 = 15;
let T_DOT: i64 = 16;
let T_DOTDOT: i64 = 17;
let T_DOTASSIGN: i64 = 18;
let T_DOTEQ: i64 = 19;
let T_DOTNEQ: i64 = 20;
let T_PLUS: i64 = 21;
let T_MINUS: i64 = 22;
let T_MUL: i64 = 23;
let T_DIV: i64 = 24;
let T_MOD: i64 = 25;
let T_PLUSEQ: i64 = 26;
let T_MINUSEQ: i64 = 27;
let T_MULEQ: i64 = 28;
let T_DIVEQ: i64 = 29;
let T_MODEQ: i64 = 30;
let T_ANDEQ: i64 = 31;
let T_OREQ: i64 = 32;
let T_XOREQ: i64 = 33;
let T_INC: i64 = 34;
let T_DEC: i64 = 35;
let T_ASSIGN: i64 = 36;
let T_EQ: i64 = 37;
let T_NEQ: i64 = 38;
let T_LT: i64 = 39;
let T_GT: i64 = 40;
let T_LTEQ: i64 = 41;
let T_GTEQ: i64 = 42;
let T_SHL: i64 = 43;
let T_SHR: i64 = 44;
let T_SHLEQ: i64 = 45;
let T_SHREQ: i64 = 46;
let T_NOT: i64 = 47;
let T_BITNOT: i64 = 48;
let T_BITAND: i64 = 49;
let T_BITOR: i64 = 50;
let T_XOR: i64 = 51;
let T_ANDAND: i64 = 52;
let T_OROR: i64 = 53;
let T_ARROW: i64 = 54;
let T_FATARROW: i64 = 55;
let T_IMPORT: i64 = 56;
let T_NAMESPACE: i64 = 57;
let T_STRUCT: i64 = 58;
let T_ENUM: i64 = 59;
let T_TYPE: i64 = 60;
let T_FN: i64 = 61;
let T_THREADFN: i64 = 62;
let T_EXPORT: i64 = 63;
let T_SIMD: i64 = 64;
let T_RECURSIVE: i64 = 65;
let T_LET: i64 = 66;
let T_VAR: i64 = 67;
let T_EXTERN: i64 = 68;
let T_CONST: i64 = 69;
let T_PAD: i64 = 70;
let T_REUSABLE: i64 = 71;
let T_IF: i64 = 72;
let T_ELSE: i64 = 73;
let T_WHILE: i64 = 74;
let T_FOR: i64 = 75;
let T_IN: i64 = 76;
let T_LOOP: i64 = 77;
let T_BLOCK: i64 = 78;
let T_GUARD: i64 = 79;
let T_MATCH: i64 = 80;
let T_RETURN: i64 = 81;
let T_BREAK: i64 = 82;
let T_CONTINUE: i64 = 83;
let T_AS: i64 = 84;
let T_TRUE: i64 = 85;
let T_FALSE: i64 = 86;
let T_NULLLIT: i64 = 87;
let T_SELF: i64 = 88;
let T_TBOOL: i64 = 89;
let T_TVARINT: i64 = 90;
let T_TI8: i64 = 91;
let T_TI16: i64 = 92;
let T_TI32: i64 = 93;
let T_TI64: i64 = 94;
let T_TU8: i64 = 95;
let T_TU16: i64 = 96;
let T_TU32: i64 = 97;
let T_TU64: i64 = 98;
let T_TF32: i64 = 99;
let T_TF64: i64 = 100;
// The opening brace of a library function body whose text the lexer skipped; integer holds
// the offset of the matching closing brace.
let T_LAZY_BODY: i64 = 101;
let T_DEFER: i64 = 102;
let T_INVALID: i64 = 255;
let TOKEN_SOURCE_LIMIT: i64 = 65536;

// Match Node.kind so comparisons can use the stored width directly.
let N_MODULE: i32 = 0;
let N_IMPORT: i32 = 1;
let N_NAMESPACE: i32 = 2;
let N_FUNCTION: i32 = 3;
let N_PARAM: i32 = 4;
let N_STRUCT: i32 = 5;
let N_FIELD: i32 = 6;
let N_ENUM: i32 = 7;
let N_VARIANT: i32 = 8;
let N_ALIAS: i32 = 9;
let N_VARIABLE: i32 = 10;
let N_BLOCK: i32 = 11;
let N_INTEGER: i32 = 12;
let N_FLOAT: i32 = 13;
let N_STRING: i32 = 14;
let N_BOOL: i32 = 15;
let N_NULL: i32 = 16;
let N_NAME: i32 = 17;
let N_UNARY: i32 = 18;
let N_BINARY: i32 = 19;
let N_CALL: i32 = 20;
let N_MEMBER: i32 = 21;
let N_INDEX: i32 = 22;
let N_SLICE: i32 = 23;
let N_ARRAY: i32 = 24;
let N_FILL: i32 = 25;
let N_RECORD: i32 = 26;
let N_IF: i32 = 27;
let N_WHILE: i32 = 28;
let N_FOR: i32 = 29;
let N_LOOP: i32 = 30;
let N_MATCH: i32 = 31;
let N_ARM: i32 = 32;
let N_RETURN: i32 = 33;
let N_BREAK: i32 = 34;
let N_CONTINUE: i32 = 35;
let N_ASSIGN: i32 = 36;
let N_EXPR_STMT: i32 = 37;
let N_TYPE_NAME: i32 = 38;
let N_TYPE_ARRAY: i32 = 39;
let N_TYPE_REF: i32 = 40;
let N_TYPE_FN: i32 = 41;
let N_TYPE_PARAM: i32 = 42;
let N_FUNCTION_VALUE: i32 = 43;
let N_GUARD: i32 = 44;
let N_CAST: i32 = 45;
let N_RANGE: i32 = 46;
let N_EMPTY: i32 = 47;
let N_BINDING: i32 = 48;
let N_TYPE_ARG: i32 = 49;
let N_EXTERN: i32 = 50;
let N_MULTI_ASSIGN: i32 = 51;
let N_PATTERN: i32 = 52;
let N_CONST_FOR: i32 = 53;
let N_TUPLE: i32 = 54;
let N_TYPEOF: i32 = 55;
let N_TYPE_DEDUCED: i32 = 56;
let N_SELF: i32 = 57;
let N_RESULT: i32 = 58;
// `defer` statement: right is its body block (upstream e1d95ed).
let N_DEFER: i32 = 59;
// `const if`: left condition, right branch fragments, third the else branch
// (another N_CONST_IF for `else const if`); integer is the fragment context,
// 0 statements, 1 initializers, 2 match arms (upstream e93d4fc).
let N_CONST_IF: i32 = 60;
// `const assert`: left condition, right N_STRING message (upstream a4ef6ca).
let N_CONST_ASSERT: i32 = 61;
// §7.16 `yield` expression inside `coro fn` (upstream v2026.6).
let N_YIELD: i32 = 62;
let CORO_TAG_NEW: i64 = 0;
let CORO_TAG_DONE: i64 = 1;
let CORO_TAG_RUNNING: i64 = 2;
let CORO_TAG_YIELD: i64 = 3;

let TY_UNKNOWN: i64 = 0;
let TY_VOID: i64 = 1;
let TY_BOOL: i64 = 2;
let TY_INT: i64 = 3;
let TY_FLOAT: i64 = 4;
let TY_ARRAY: i64 = 5;
let TY_SLICE: i64 = 6;
let TY_REF: i64 = 7;
let TY_STRUCT: i64 = 8;
let TY_ENUM: i64 = 9;
let TY_FN: i64 = 10;
let TY_GENERIC: i64 = 11;
let TY_NAME: i64 = 12;
let TY_TUPLE: i64 = 13;
// Interned specialization argument. Only its count participates in inference.
let TY_EXTENT: i64 = 14;
let TYPE_UNKNOWN: i64 = -1;
let TYPE_VOID: i64 = 0;
let TYPE_BOOL: i64 = 1;
let TYPE_I8: i64 = 2;
let TYPE_I16: i64 = 3;
let TYPE_I32: i64 = 4;
let TYPE_I64: i64 = 5;
let TYPE_U8: i64 = 6;
let TYPE_U16: i64 = 7;
let TYPE_U32: i64 = 8;
let TYPE_U64: i64 = 9;
let TYPE_F32: i64 = 10;
let TYPE_F64: i64 = 11;
let TYPE_STRING: i64 = 12;
let F_VAR: i64 = 1;
let F_CONST: i64 = 2;
let F_EXPORT: i64 = 4;
let F_EXTERN: i64 = 8;
let F_RECURSIVE: i64 = 16;
let F_REFERENCE: i64 = 32;
let F_TAIL: i64 = 64;
let F_GENERIC: i64 = 128;
let F_CHECKED: i64 = 256;
let F_UNSIGNED: i64 = 512;
let F_INCLUSIVE: i64 = 1024;
let F_IMPLICIT_RETURN: i64 = 2048;
let F_CAPTURE: i64 = 4096;
let F_REACHABLE: i64 = 8192;
let F_BOUNDS_PROVEN: i64 = 16384;
let F_SIMD: i64 = 32768;
let F_THREAD: i64 = 65536;
let F_REUSABLE: i64 = 131072;
let F_REUSABLE_SLICES: i64 = 262144;
let F_PAD: i64 = 524288;
let F_CHECKFREE: i64 = 1048576;
let F_INLINE: i64 = 2097152;
let F_NONLOCAL: i64 = 4194304;
let F_MULTI: i64 = 8388608;
let F_DEFAULT: i64 = 16777216;
let F_EARLY: i64 = 33554432;
let F_EXPLICIT_PARAMS: i64 = 67108864;
let F_BLOCK_HAS_DECL: i64 = 67108864;
let F_INDEX_TYPE: i64 = 134217728;
let F_BOUND_TYPE: i64 = 268435456;
let F_FROM_END: i64 = 536870912;
let F_TO_END: i64 = 1073741824;
let F_VARIABLE_MODE: i64 = 2147483648;
let F_BROKEN: i64 = 4294967296;
let F_DISPATCH: i64 = 8589934592;
let F_SYNTHETIC: i64 = 17179869184;
let F_REFERENCE_CONTEXT: i64 = 34359738368;
let F_DIVERGES: i64 = 68719476736;
let F_RETURNS: i64 = 137438953472;
let F_FORMAT_RAW: i64 = 274877906944;
let F_PROPERTY: i64 = 549755813888;
let F_RETURN_MOVE: i64 = 1099511627776;
let F_RESULT_TEMP: i64 = 2199023255552;
// A library function body block whose tokens are parsed when the checker first reaches it.
let F_DEFERRED: i64 = 4398046511104;
// An inlined formal parameter N_VARIABLE created by optimizer (shares bit 42 with F_DEFERRED, which is N_BLOCK-only).
let F_INLINED_PARAM: i64 = 4398046511104;
// A `root struct` declaration: independently stored fields under one owner.
let F_ROOT: i64 = 8796093022208;
// An array-only branch join still awaiting a slice destination.
let F_ARRAY_JOIN: i64 = 17592186044416;
// Bits 45 and 46 are the Wasm print-analysis cache. This storage bit
// is omitted from the public IR dump.
let F_HAS_EXTRA: i64 = 140737488355328;
// A `deprecated` function declaration (spec §7.15).
let F_DEPRECATED: i64 = 281474976710656;
// §5.5 linear types & trusted functions (upstream v2026.6).
let F_TRUSTED: i64 = 562949953421312;
let F_LINEAR: i64 = 1125899906842624;
let F_LINEAR_MOVE: i64 = 2251799813685248;
let F_POOL_CHECK: i64 = 4503599627370496;
let F_FILLS_LINEAR: i64 = 9007199254740992;
// §7.16 stackless coroutines (upstream v2026.6).
let F_CORO: i64 = 18014398509481984;
let F_HIDDEN: i64 = 36028797018963968;
let F_CORO_RESUME_FN: i64 = 72057594037927936;
let F_CORO_SETTLED: i64 = 4611686018427387904;
let TF_UNSIGNED: i64 = 1;
let TF_OPTIONAL: i64 = 2;
let TF_CONST: i64 = 4;
let TF_LINEAR: i64 = 8;
let A_FIXED: i64 = 0;
let A_VAR: i64 = 1;
let A_LIMITED: i64 = 2;
let A_GROW: i64 = 3;
let A_GROWSHRINK: i64 = 4;
let A_SLICE: i64 = 5;
let S_FUNCTION: i64 = 1;
let S_GLOBAL: i64 = 2;
let S_PARAMETER: i64 = 4;
let S_MUTABLE: i64 = 8;
let S_TYPE: i64 = 16;
let S_EXTERN: i64 = 32;
let S_BUILTIN: i64 = 64;
let S_CAPTURE: i64 = 128;
// A parameter a literal argument binds alone: a constant of unknown value
// that adapts where it is used (upstream §7.7).
let S_LITERAL: i64 = 256;
let S_CORO_PARAM: i64 = 512;

struct Source {
    path_start: i64 = 0, path_len: i64 = 0,
    text_start: i64 = 0, text_len: i64 = 0,
    token_start: i64 = 0, token_end: i64 = 0, root: i64 = -1, next_decl: i64 = -1,
    library: bool = false, fetched: bool = false, main_thread_only: bool = false,
}
struct Token {
    // For T_IDENT, integer holds the spelling hash, text_start the one-based
    // intern number (0 before worker merge) and flags a contextual keyword tag.
    integer: i64 = 0,
    start: i32 = 0, end: i32 = 0,
    text_start: i32 = 0, text_len: i32 = 0,
    line: i32 = 1,
    source: u16 = 0, kind: u8 = 0, flags: u8 = 0,
}
struct Node {
    integer: i64 = 0, flags: i64 = 0,
    kind: i32 = 0, token: i32 = -1,
    first: i32 = -1, last: i32 = -1, next: i32 = -1,
    left: i32 = -1, right: i32 = -1, third: i32 = -1,
    type_id: i32 = -1, symbol: i32 = -1,
    scope: i32 = -1, aux: i32 = -1,
}
struct NodeExtra {
    node: i32 = -1, origin: i32 = -1, captures: i32 = -1, named_results: i32 = -1,
    coerced_type: i32 = -1, expansion_binding: i32 = -1, wide_aux: i64 = -1,
}
struct TokenColumn { token: i32, column: i32 }

// Goose's as! converts floating-point values numerically. Use the byte image
// of one scalar to preserve its bits, including signed zero and NaN payloads.
fn float_bits(value: f64) -> i64 {
    let values: f64[1] = [value];
    let bytes = bytes_of(values);
    var bits: u64 = 0;
    for i in 0..8 { bits |= (bytes[i] as u64) << (i * 8); }
    return bits as! i64;
}
// Keep out-of-line so callers like opt_node/cg_expr_body do not inherit region marks.
recursive fn float_from_bits(bits: i64) -> f64 {
    // One eight-byte element in the growable array image format.
    var image: u8[9] = [8, 0, 0, 0, 0, 0, 0, 0, 0];
    let value = bits as! u64;
    for i in 0..8 { image[i + 1] = (value >> (i * 8)) as! u8; }
    let values, ok = from_bytes<f64[>..]>(image);
    assert(ok);
    return values[0];
}
inline fn token_float(t: const Token&) -> f64 { return float_from_bits(t.integer); }
inline fn set_token_float(t: Token&, value: f64) { t.integer = float_bits(value); }
inline fn node_float(n: const Node&) -> f64 { return float_from_bits(n.integer); }
inline fn set_node_float(n: Node&, value: f64) { n.integer = float_bits(value); }
// kind, element, count, flags and declaration identify a type for lookup
// (type_find): whoever changes one of them on an existing type reindexes it.
struct Type {
    // Hot cache line (bytes 0..63):
    flags: i64 = 0, size: i64 = 0, count: i64 = 0,
    // Wasm emission's memoized layout predicates, keyed by this type's own ID so a
    // copied type never inherits them: (id + 1) << 16 | known/value bit pairs.
    codegen_memo: i64 = 0,
    align: i32 = 1, element: i32 = -1, declaration: i32 = -1, first: i32 = -1,
    pool: i32 = -1, index_type: i32 = -1,
    kind: u8 = 0, array_kind: u8 = 0, storage: u8 = 0, length_storage: i8 = -1,
    holds_linear: bool = false, length_explicit: bool = false,
    is_coro_state: bool = false, has_frame: bool = false,
    // Cold tail (bytes 64..103):
    cc_frame_size_cache: i64 = -1,
    name_token: i32 = -1, prefix: i32 = -1, tail: i32 = -1, arguments: i32 = -1,
    coro_inst: i32 = -1,
    // C emission's memoized layout predicates and sizes, keyed by this type's own ID.
    cc_memo_id: i32 = -1,
    cc_memo_flags: u32 = 0,
    cc_region_width_cache: i32 = -1,
}
struct Symbol {
    flags: i64 = 0, offset: i64 = 0,
    name_token: i32 = -1, type_id: i32 = -1, node: i32 = -1,
    scope: i32 = -1, slot: i32 = -1, next: i32 = -1,
    owner: i32 = -1, index: i32 = -1, provenance: i32 = -1,
    name_next: i32 = -1, component_owner: i32 = -1, component: i32 = -1,
}
struct Diagnostic {
    source: i64 = 0, start: i64 = 0, end: i64 = 0,
    line: i64 = 1, column: i64 = 1,
    message_start: i64 = 0, message_len: i64 = 0, severity: i64 = 1,
}
// A type identity bucket (type_find): its chain in ascending type ID. Paired
// tables share an array, as each array costs a region.
struct TypeBucket { head: i64 = -1, tail: i64 = -1 }
// An indexed type's successor in its bucket's chain, and its bucket hash.
struct TypeLink { next: i64 = -1, hash: i64 = 0 }
// Library nodes the optimizer copied into the program's own code (upstream
// Inliner::AtCallSite), nodes first until end: a failed check at one reports
// the line of site, the program's call into the library (location_token).
struct InlineSite { first: i64 = 0, end: i64 = 0, site: i64 = -1 }
// Active generic/stdlib instantiation frames for diagnostics (upstream 2b509397).
struct InstantiationSite { decl_node: i64 = -1, call_token: i64 = -1 }
let CACHE_PROBE_ABSENT_FILE: i64 = 0;
let CACHE_PROBE_DIR: i64 = 1;
let CACHE_PROBE_FILE: i64 = 2;
struct CacheProbe {
    kind: i64 = 0,
    path_start: i64 = 0, path_len: i64 = 0,
    data_start: i64 = 0, data_len: i64 = 0,
}
struct CoroDecl {
    fn_node: i32 = -1,
    frame_struct: i32 = -1,
    resume_fn: i32 = -1,
    result_fn: i32 = -1,
    yield_type_node: i32 = -1,
    resume_type_node: i32 = -1,
    param_count: i32 = 0,
    result_count: i32 = 0,
    deprecated: bool = false,
}
struct CoroInst {
    decl: i32 = -1,
    frame_type: i32 = -1,
    state_type: i32 = -1,
    state_struct: i32 = -1,
    yield_type: i32 = -1,
    resume_type: i32 = -1,
    results_start: i32 = 0,
    results_len: i32 = 0,
    first_slot: i32 = 1,
    yield_count: i32 = 0,
    prologue_stmts: i32 = 0,
    layout_state: i8 = 0,
    sig_known: bool = false,
    accepts_all: bool = false,
    accepts_start: i32 = 0,
    accepts_len: i32 = 0,
}
struct CoroYield {
    tag: i32 = 0,
    for_call_fn: i32 = -1,
    for_call_inst: i32 = -1,
    frame_sym: i32 = -1,
    resumed_sym: i32 = -1,
    kept_start: i32 = 0,
    kept_len: i32 = 0,
    accepts_start: i32 = 0,
    accepts_len: i32 = 0,
}
struct CoroKept {
    sym: i32 = -1,
    store_node: i32 = -1,
    load_node: i32 = -1,
}
struct CoroForInfo {
    for_node: i32 = -1,
    ctr_sym: i32 = -1,
    end_sym: i32 = -1,
}
struct CoroOneOf {
    sym: i32 = -1,
    accepts_start: i32 = 0,
    accepts_len: i32 = 0,
}
// Token.flags bit 7 caches p.sources[token.source].library for O(1) library_token().
let TOK_LIB: u8 = 128;

// Contextual keyword tags stored in Token.flags on T_IDENT (0 = ordinary identifier).
// Keep the function modifiers together through CTX_CORO.
let CTX_INLINE: u8 = 1;
let CTX_CHECKFREE: u8 = 2;
let CTX_TRUSTED: u8 = 3;
let CTX_DEPRECATED: u8 = 4;
let CTX_CORO: u8 = 5;
let CTX_LINEAR: u8 = 6;
let CTX_FROM: u8 = 7;
let CTX_UPTO: u8 = 8;
let CTX_ROOT: u8 = 9;
let CTX_YIELD: u8 = 10;
let CTX_RESUME: u8 = 11;
let CTX_ASSERT: u8 = 12;
let CTX_UNDERSCORE: u8 = 13;
let LEX_KW8_MUL: u64 = 9470608009204441225;

struct IdentHashSlot {
    packed: u64 = 0,
    // Low 32 bits hold the full identifier number. Higher bits store its keyword tag.
    meta: u64 = 0,
}
struct IdentEntry {
    packed: u64 = 0,
    hash: u32 = 0,
    start: i32 = 0,
    length: i32 = 0,
    ctx_kw: u8 = 0,
    builtin: i8 = -1,
}
root struct IdentPool {
    slots: IdentHashSlot[>..] = [],
    entries: IdentEntry[>..] = [],
}
fn ident_pool_reset(pool: IdentPool&) {
    pool.slots.clear();
    pool.entries.clear();
}
fn ident_classify_ctx(name: const u8[:]) -> u8 {
    let n = name.len;
    if n == 0 || n > 10 { return 0; }
    let c = name[0];
    if n == 1 { if c == '_' { return CTX_UNDERSCORE; } return 0; }
    if c == 'a' { if n == 6 && same_bytes(name, "assert") { return CTX_ASSERT; } return 0; }
    if c == 'c' {
        if n == 4 && same_bytes(name, "coro") { return CTX_CORO; }
        if n == 9 && same_bytes(name, "checkfree") { return CTX_CHECKFREE; }
        return 0;
    }
    if c == 'd' { if n == 10 && same_bytes(name, "deprecated") { return CTX_DEPRECATED; } return 0; }
    if c == 'f' { if n == 4 && same_bytes(name, "from") { return CTX_FROM; } return 0; }
    if c == 'i' { if n == 6 && same_bytes(name, "inline") { return CTX_INLINE; } return 0; }
    if c == 'l' {
        if n == 6 && same_bytes(name, "linear") { return CTX_LINEAR; }
        return 0;
    }
    if c == 'r' {
        if n == 4 && same_bytes(name, "root") { return CTX_ROOT; }
        if n == 6 && same_bytes(name, "resume") { return CTX_RESUME; }
        return 0;
    }
    if c == 't' { if n == 7 && same_bytes(name, "trusted") { return CTX_TRUSTED; } return 0; }
    if c == 'u' { if n == 4 && same_bytes(name, "upto") { return CTX_UPTO; } return 0; }
    if c == 'y' { if n == 5 && same_bytes(name, "yield") { return CTX_YIELD; } return 0; }
    return 0;
}
fn ident_classify_builtin(name: const u8[:]) -> i8 {
    if name.len < 3 || name.len > 22 { return -1; }
    let first = name[0];
    if first == 'a' {
        if same_bytes(name, "assert") { return 3; } if same_bytes(name, "abort") { return 4; }
        if same_bytes(name, "append") { return 25; } if same_bytes(name, "alloc_index") { return 30; }
        if same_bytes(name, "alloc_ref") { return 31; } if same_bytes(name, "alloc_slice") { return 33; }
    } else if first == 'b' { if same_bytes(name, "bytes_of") { return 17; } }
    else if first == 'c' {
        if same_bytes(name, "copy") { return 15; } if same_bytes(name, "cap") { return 22; }
        if same_bytes(name, "clear") { return 29; } if same_bytes(name, "check_length") { return 39; }
    } else if first == 'd' { if same_bytes(name, "default") { return 14; } }
    else if first == 'e' {
        if same_bytes(name, "exit") { return 5; } if same_bytes(name, "embed_shader") { return 19; }
        if same_bytes(name, "embed_file") { return 20; }
    } else if first == 'f' {
        if same_bytes(name, "format") { return 2; } if same_bytes(name, "from_bytes") { return 18; }
        if same_bytes(name, "free") { return 32; } if same_bytes(name, "free_slice") { return 35; }
    } else if first == 'h' { if same_bytes(name, "hardware_threads") { return 6; } }
    else if first == 'i' { if same_bytes(name, "index_of") { return 23; } }
    else if first == 'l' { if same_bytes(name, "len") { return 21; } }
    else if first == 'm' { if same_bytes(name, "move_from") { return 40; } }
    else if first == 'p' {
        if same_bytes(name, "print") { return 0; } if same_bytes(name, "push") { return 24; }
        if same_bytes(name, "pop") { return 26; } if same_bytes(name, "pop_n") { return 27; }
    } else if first == 'q' {
        if same_bytes(name, "qput") { return 10; } if same_bytes(name, "qget") { return 11; }
        if same_bytes(name, "qpoll") { return 12; } if same_bytes(name, "qlimit") { return 13; }
    } else if first == 'r' {
        if same_bytes(name, "resize") { return 28; } if same_bytes(name, "realloc_slice") { return 34; }
        if same_bytes(name, "range_index") { return 38; } if same_bytes(name, "replace") { return 42; }
        if same_bytes(name, "resume") { return 43; } if same_bytes(name, "result") { return 44; }
    } else if first == 's' {
        if same_bytes(name, "str") { return 1; } if same_bytes(name, "src_file") { return 36; }
        if same_bytes(name, "src_line") { return 37; }
    } else if first == 't' {
        if same_bytes(name, "thread_spawn") { return 7; } if same_bytes(name, "thread_spawn_contained") { return 8; }
        if same_bytes(name, "thread_wait") { return 9; } if same_bytes(name, "to_bytes") { return 16; }
        if same_bytes(name, "take") { return 41; }
    }
    return -1;
}
inline fn ident_hash_pack(bytes: const u8[:]) -> u64, u32 {
    var packed: u64 = 0;
    var shift: u64 = 0;
    var n = bytes.len; if n > 8 { n = 8; }
    for i in 0..n { packed |= (bytes[i] as u64) << shift; shift += 8; }
    let prod = packed * LEX_KW8_MUL;
    var h = ((prod >> 32) ^ (prod >> 48)) as! u32;
    if bytes.len <= 8 { return packed, h; }
    for i in 8..bytes.len { h = (h ^ (bytes[i])) * 16777619; }
    return 0, h;
}

root struct CoroData {
    decls: CoroDecl[>..] = [],
    insts: CoroInst[>..] = [],
    yields: CoroYield[>..] = [],
    kept: CoroKept[>..] = [],
    for_loops: CoroForInfo[>..] = [],
    oneofs: CoroOneOf[>..] = [],
    results: i32[>..] = [],
    accepts: i32[>..] = [],
    accepted_flags: bool[>..] = [],
    fn_inst_nodes: i32[>..] = [],
    fn_inst_ids: i32[>..] = [],
}
fn coro_reset(c: CoroData&) {
    c.decls.clear(); c.insts.clear(); c.yields.clear(); c.kept.clear();
    c.for_loops.clear(); c.oneofs.clear(); c.results.clear(); c.accepts.clear();
    c.accepted_flags.clear(); c.fn_inst_nodes.clear(); c.fn_inst_ids.clear();
}
struct DiagnosticLines { start: i64 = 0, count: i64 = 0 }
root struct DiagnosticIndex {
    sources: DiagnosticLines[>..] = [],
    lines: i64[>..] = [],
    errors: i32[>..] = [], warnings: i32[>..] = [],
    error_count: i64 = 0, warning_count: i64 = 0,
}
fn diagnostic_index_reset(index: DiagnosticIndex&) {
    index.sources.clear(); index.lines.clear();
    index.errors.clear(); index.warnings.clear();
    index.error_count = 0; index.warning_count = 0;
}
// One thread's part of the node, symbol and extra tables, while several threads
// add to them. The tables are grown beforehand. Behind their first entries they
// consist of blocks, which the threads own in turns, so none has to wait for
// another. The entries that a thread leaves unused are blank.
let SHARE_NODES: i64 = 16384;
let SHARE_SYMBOLS: i64 = 1024;
let SHARE_EXTRAS: i64 = 1024;
struct ShareCursor { start: i64, limit: i64, size: i64, at: i64 = 0, stop: i64 = 0, blocks: i64 = 0 }
// Each function's effects, return roots and captured environments, indexed by function symbol.
struct CheckFnLists {
    eff_first: i32 = -1, eff_last: i32 = -1, eff_count: i32 = 0,
    ret_first: i32 = -1, ret_last: i32 = -1, env_head: i32 = -1,
}
// The checker's tables with an entry for each node or symbol. While several
// threads check functions, a new block of nodes or symbols gets its entries too.
struct CheckColumns {
    root_nodes: i32[>..]&,
    variable_lookup: i32[>..]&, root_symbols: i32[>..]&, link_scopes: i32[>..]&, name_hashes: i32[>..]&, fn_lists: CheckFnLists[>..]&,
    reparse_body_tok: i32[>..]&, reparse_body_node: i32[>..]&,
    // Pairs of a token made for a synthetic name, and the token that it got its place from.
    token_copies: i32[>..]&,
    // How many entries node_extra_slots has.
    extra_neg: i64 = 0,
}
struct TableShare {
    worker: i64, workers: i64,
    nodes: ShareCursor, symbols: ShareCursor, extras: ShareCursor,
    check: CheckColumns&? = null,
    // By node: the call that a copied library node reports at, plus one, and the optimizer's state.
    sites: i32[>..]&, states: u8[>..]&,
    full: bool = false,
}
struct Program {
    diag_index: DiagnosticIndex&,
    text: u8[>..]&, messages: u8[>..]&, sources: Source[>..]&,
    tokens: Token[>..]&, nodes: Node[>..]&, types: Type[>..]&,
    node_extra_slots: i32[>..]&, node_extra_direct: i32[>..]&, node_extras: NodeExtra[>..]&,
    node_extra_neg: i64 = 0,
    token_columns: TokenColumn[>..]&,
    symbols: Symbol[>..]&, diagnostics: Diagnostic[>..]&, warnings: Diagnostic[>..]&,
    // Memoized type properties (type * 8 + property, value + 1; 0 unknown)
    // and the builtin symbol of each builtin ID (-1 none yet).
    // Cached type predicates (checker: properties 0..6; C codegen: 7 = concrete),
    // stored as result + 1 so 0 means unknown.
    type_properties: i8[>..]&, builtin_symbols: i64[>..]&,
    // Type identity index (type_find): its buckets, each indexed type's link,
    // and how many types are indexed so far.
    type_buckets: TypeBucket[>..]&, type_links: TypeLink[>..]&,
    type_indexed: i64 = 0,
    // Per type, the type property scan that last queued it (check_type_property_scan).
    type_scan_marks: i64[>..]&, type_scan_stamp: i64 = 0,
    // Per type, life_holds_walk's answer (0 unknown, 1 no, 2 yes). Lifetime
    // analysis only adds types and nodes, so an answer stays valid.
    type_holds: i64[>..]&,
    // Memoized check_enum_fixed_reason keyed by enum variant list head t.first (value + 1; 0 unknown).
    enum_fixed_cache: i8[>..]&,
    entry: i64 = -1, first_decl_source: i64 = -1, initial_pages: i64 = 16, maximum_pages: i64 = 256,
    optimization: i64 = 0, jobs: i64 = 1, debug: bool = false,
    pointer_bytes: i64 = 4,
    // wide: the direct Wasm target with 64-bit memory (--wasm-memory64).
    // pointer_bytes is 8 there as on the native target; a growable array's
    // control is six address-sized words, control_bytes of them.
    wide: bool = false, control_bytes: i64 = 24, control_align: i64 = 4,
    library: bool = false,
    // c_host: --header or --shared C-host build (checks reachable exports/main/threads
    // without checking unreached functions; emits goose_init/goose_exit instead of main).
    c_target: bool = false, c_host: bool = false, shared: bool = false, separate_runtime: bool = false,
    // check_only: --check or --parse, where a program that declares no main
    // is checked on its own (upstream nomain). reachable_program: unreached
    // functions are not checked (the reference checker's
    // GOOSE_REACHABLE_PROGRAM build, squid-lang upstream-32a4f44 patch 03).
    check_only: bool = false, reachable_program: bool = false,
    dump_ir: bool = false,
    saw_inline_checkfree: bool = false, has_checked_checkfree: bool = false, any_linear_type: bool = false, has_expansion_bindings: bool = false,
    has_optional_operand: bool = false, has_unsafe_ref_cast: bool = false, unsafe_ref_cast_exact: bool = true,
    // Set during speculative emission if named-result analysis reads symbol.provenance.
    emission_needs_proof: bool = false,
    // Time the lifetime pass took, reported apart from type checking.
    lifetime_ns: i64 = 0,
    // The program's total const for expansion size (upstream ExpansionClone,
    // whose reference build raises it to 1000000).
    expansion_limit: i64 = 100000,
    // --stack-reserve: the address space per data stack the generated C asks
    // for (GS_STACK_RESERVE), or 0 for the runtime's 2 GiB.
    stack_reserve: i64 = 0,
    // Code generation: a `defer` body may run while a nonlocal return passes
    // through its function (mark_unwinding_functions).
    unwinding: bool = false,
    // Native code generation: F_UNWINDS marks every function a return may
    // leave, with or without defers (marked when first needed).
    leaving_marked: bool = false,
    // Library code inlined into the program's code, in ascending first.
    inline_sites: InlineSite[>..]&,
    // Empty unless several threads checked the types. Then how many symbols and
    // nodes there were before, followed by what one thread would have done since,
    // in that order: each is a function's symbol times 4, plus an ORDER number.
    function_order: i64[>..]&,
    // Several threads couldn't check the program: load it and check it again on one.
    check_restart: bool = false,
    // Active generic/stdlib instantiation call stack for diagnostic notes.
    instantiation_stack: InstantiationSite[>..]&, instantiation_depth: i64 = 0,
    // Direct Wasm data regions: region_profile[i] is the bytes region i was
    // seen to need (--wasm-region-profile), the weight of its share of memory;
    // region_stats makes the module keep each region's high-water mark.
    region_profile: i64[>..]&, region_stats: bool = false, bundled_host: bool = false, unchecked_indices: bool = false, wasm_names: bool = false, wasm_debug_map: bool = false, separate_stacks: i64 = 0, wasm_word_views: bool = false, wasm_outline: bool = false, worker_arrays: bool = false,
    wasm_sparse_stacks: bool = false, wasm_stack_reserve: i64 = 0,
    sparse_start: i64 = 1, // where the first of these stacks starts, in strides
    sparse_words: i64 = 134217728, // where the first stack starts with wasm_word_views
    wasm_multi_memory: bool = false, wasm_flat_pool: bool = false, wasm_multi_memory_count: i64 = 96, wasm_custom_page_sizes: bool = false,
    // Each identifier has one stable number, even when the probe table grows.
    idents: IdentPool&, ident_count: i64 = 0,
    // Incremental build cache observation log (populated only when --cache-dir is active).
    cache_probes: CacheProbe[>..]&, cache_probe_text: u8[>..]&,
    record_cache_deps: bool = false,
    // Incremental lifetime certificate cache state (spans into cache_probe_text).
    cache_dir_start: i64 = 0, cache_dir_len: i64 = 0,
    cache_compiler_start: i64 = 0, cache_compiler_len: i64 = 0,
    life_cert_hex_start: i64 = 0, life_cert_hex_len: i64 = 0,
    life_cert_data_start: i64 = 0, life_cert_data_len: i64 = 0,
    life_isl_hex_start: i64 = 0, life_isl_hex_len: i64 = 0,
    life_isl_data_start: i64 = 0, life_isl_data_len: i64 = 0,
    life_cache_hit: bool = false,
    life_isl_hits: i64 = 0, life_isl_total: i64 = 0,
    coro: CoroData&,
    // optimize_program may use several threads (native_overlap_allowed).
    optimize_shared: bool = false,
    share: TableShare&? = null,
}
fn coro_fn_inst_get(p: const Program&, fn_node: i64) -> i64 {
    var i = p.coro.fn_inst_nodes.len;
    while i > 0 {
        i -= 1;
        if p.coro.fn_inst_nodes[i] == fn_node { return p.coro.fn_inst_ids[i]; }
    }
    return -1;
}
fn coro_fn_inst_set(p: Program&, fn_node: i64, inst_id: i64) {
    for i in 0..p.coro.fn_inst_nodes.len {
        if p.coro.fn_inst_nodes[i] == fn_node { p.coro.fn_inst_ids[i] = inst_id as i32; return; }
    }
    p.coro.fn_inst_nodes.push(fn_node as i32);
    p.coro.fn_inst_ids.push(inst_id as i32);
}
fn coro_for_find(p: const Program&, for_node: i64) -> i64 {
    var i = p.coro.for_loops.len;
    while i > 0 {
        i -= 1;
        if p.coro.for_loops[i].for_node == for_node { return i; }
    }
    return -1;
}
fn coro_oneof_find(p: const Program&, sym: i64) -> i64 {
    var i = p.coro.oneofs.len;
    while i > 0 {
        i -= 1;
        if p.coro.oneofs[i].sym == sym { return i; }
    }
    return -1;
}
fn coro_synth_ident(p: Program&, base_tok: i64, name: const u8[:]) -> i64 {
    var line: i32 = 1; var src: u16 = 0; var lib_fl: u8 = 0;
    if base_tok >= 0 && base_tok < p.tokens.len {
        let bt: const Token& = p.tokens[base_tok];
        line = bt.line; src = bt.source; lib_fl = bt.flags & TOK_LIB;
    }
    let text_start = p.text.len;
    p.text.append(name);
    let tid = p.tokens.len;
    p.tokens.push(Token {
        start: text_start as i32, end: (text_start + name.len) as i32,
        text_start: 0, text_len: 0,
        line: line, source: src, kind: T_IDENT as u8, flags: lib_fl,
    });
    intern_ident_token(p, tid);
    return tid;
}
fn coro_synth_string(p: Program&, base_tok: i64, text: const u8[:]) -> i64 {
    var line: i32 = 1; var src: u16 = 0; var st: i32 = 0; var en: i32 = 0; var lib_fl: u8 = 0;
    if base_tok >= 0 && base_tok < p.tokens.len {
        let bt: const Token& = p.tokens[base_tok];
        line = bt.line; src = bt.source; st = bt.start; en = bt.end; lib_fl = bt.flags & TOK_LIB;
    }
    let text_start = p.text.len;
    p.text.append(text);
    let tid = p.tokens.len;
    p.tokens.push(Token {
        start: st, end: en,
        text_start: text_start as i32, text_len: text.len as i32,
        line: line, source: src, kind: T_STRLIT as u8, flags: lib_fl,
    });
    return tid;
}
fn program_note_cache_probe(p: Program&, kind: i64, path: const u8[:], data: const u8[:] = "") {
    if !p.record_cache_deps { return; }
    let pstart = p.cache_probe_text.len;
    p.cache_probe_text.append(path);
    let dstart = p.cache_probe_text.len;
    if data.len > 0 { p.cache_probe_text.append(data); }
    p.cache_probes.push(CacheProbe {
        kind: kind,
        path_start: pstart, path_len: path.len,
        data_start: dstart, data_len: data.len,
    });
}
fn bytes_hash(bytes: u8[:]) -> i64 {
    var hash: u32 = 2166136261;
    for byte in bytes { hash = (hash ^ (byte)) * 16777619; }
    return hash;
}
fn intern_ident_grow(pool: IdentPool&) {
    let new_size = if pool.slots.len > 0 { pool.slots.len * 2 } else { 1024 };
    // A rehash only grows the table. Preserve its extent while rebuilding
    // the probe chains so callers cannot invalidate an outstanding view.
    for i in 0..pool.slots.len { pool.slots[i] = IdentHashSlot {}; }
    while pool.slots.len < new_size { pool.slots.push(IdentHashSlot {}); }
    let new_mask = new_size - 1;
    for i in 0..pool.entries.len {
        let ent: const IdentEntry& = pool.entries[i];
        let meta: u64 = ((i + 1) as u64) | ((ent.ctx_kw as u64) << 32);
        var slot = (ent.hash) & new_mask;
        while pool.slots[slot].meta != 0 { slot = (slot + 1) & new_mask; }
        pool.slots[slot] = IdentHashSlot { packed: ent.packed, meta: meta };
    }
}
fn intern_ident_add(p: Program&, slot: i64, start: i64, length: i64, packed: u64, hash: u32) -> u64 {
    let name = p.text[start..start + length];
    let ctx = ident_classify_ctx(name);
    let pool: IdentPool& = p.idents;
    pool.entries.push(IdentEntry {
        packed: packed, hash: hash, start: start as i32, length: length as i32,
        ctx_kw: ctx, builtin: ident_classify_builtin(name),
    });
    let id = pool.entries.len;
    p.ident_count = id;
    let meta = (id as u64) | ((ctx as u64) << 32);
    pool.slots[slot] = IdentHashSlot { packed: packed, meta: meta };
    return meta;
}
// Identifiers are nonempty and contain no NUL bytes. Up to eight bytes
// in source order therefore have an exact, nonzero representation in a u64.
// Longer names use a zero packed key and are compared byte for byte.
fn intern_ident_short(p: Program&, start: i64, length: i64, packed: u64, hash: u32) -> u64 {
    let pool: IdentPool& = p.idents;
    if 2 * (pool.entries.len + 1) > pool.slots.len { intern_ident_grow(pool); }
    let mask = pool.slots.len - 1;
    var slot = (hash) & mask;
    loop {
        let hs: const IdentHashSlot& = pool.slots[slot];
        if hs.packed == packed { return hs.meta; }
        if hs.meta == 0 { return intern_ident_add(p, slot, start, length, packed, hash); }
        slot = (slot + 1) & mask;
    }
}
fn intern_ident_long(p: Program&, start: i64, length: i64, hash: u32) -> u64 {
    let pool: IdentPool& = p.idents;
    if 2 * (pool.entries.len + 1) > pool.slots.len { intern_ident_grow(pool); }
    let mask = pool.slots.len - 1;
    var slot = (hash) & mask;
    let long_key: u64 = ((1 as u64) << 63) | (((length as u64) & 0x7fffffff) << 32) | (hash);
    let text: const u8[:] = p.text;
    loop {
        let hs: const IdentHashSlot& = pool.slots[slot];
        if hs.meta == 0 { return intern_ident_add(p, slot, start, length, long_key, hash); }
        if hs.packed == long_key {
            let id = (hs.meta & 0xffffffff) as i64;
            let ent: const IdentEntry& = pool.entries[id - 1];
            let rs = ent.start as i64;
            if same_bytes(text[rs..rs + length], text[start..start + length]) { return hs.meta; }
        }
        slot = (slot + 1) & mask;
    }
}
fn intern_ident_token(p: Program&, token_id: i64) {
    let t: const Token& = p.tokens[token_id];
    let start = t.start as i64; let length = (t.end - t.start) as i64;
    let packed, h = ident_hash_pack(p.text[start..start + length]);
    let meta = if length > 0 && length <= 8 && packed != 0 { intern_ident_short(p, start, length, packed, h) }
               else { intern_ident_long(p, start, length, h) };
    p.tokens[token_id].integer = h;
    p.tokens[token_id].text_start = (meta & 0xffffffff) as i32;
    p.tokens[token_id].flags = ((meta >> 32) as u8) | (p.tokens[token_id].flags & TOK_LIB);
}
// Negative key = exact canonical interned T_IDENT id (-text_start); non-negative = fallback hash.
inline fn token_ident_key(p: Program&, token: i64) -> i64 {
    if token < 0 || token >= p.tokens.len { return 2166136261 & 0x7fffffff; }
    let t: const Token& = p.tokens[token];
    if t.kind == T_IDENT && t.text_start > 0 { return -(t.text_start as i64); }
    return bytes_hash(p.text[t.start..t.end]) & 0x7fffffff;
}
inline fn same_bytes(a: u8[:], b: u8[:]) -> bool {
    if a.len != b.len { return false; }
    for c, i in a { if c != b[i] { return false; } }
    return true;
}
inline fn token_text(p: Program&, token: i64) -> u8[:] {
    if token < 0 || token >= p.tokens.len { return ""; }
    let t: const Token& = p.tokens[token];
    return p.text[t.start..t.end];
}
inline fn token_text_ro(p: const Program&, token: i64) -> const u8[:] {
    if token < 0 || token >= p.tokens.len { return ""; }
    let t: const Token& = p.tokens[token];
    return p.text[t.start..t.end];
}
inline fn same_name(p: const Program&, a: i64, b: i64) -> bool {
    if a == b { return true; }
    if a < 0 || a >= p.tokens.len || b < 0 || b >= p.tokens.len {
        return same_bytes(token_text_ro(p, a), token_text_ro(p, b));
    }
    let left: const Token& = p.tokens[a]; let right: const Token& = p.tokens[b];
    if left.kind == T_IDENT && right.kind == T_IDENT && left.text_start > 0 && right.text_start > 0 {
        return left.text_start == right.text_start;
    }
    return same_bytes(p.text[left.start..left.end], p.text[right.start..right.end]);
}
inline fn token_is(p: const Program&, token: i64, text: const u8[:]) -> bool {
    if token < 0 || token >= p.tokens.len { return same_bytes("", text); }
    let value: const Token& = p.tokens[token];
    return same_bytes(p.text[value.start..value.end], text);
}
fn format_token_location(p: const Program&, token: i64, out: u8[>..]&) {
    if token < 0 || token >= p.tokens.len { out.append("<unknown>"); return; }
    let t: const Token& = p.tokens[token];
    if t.source < p.sources.len {
        let s: const Source& = p.sources[t.source];
        out.append(p.text[s.path_start..s.path_start + s.path_len]);
        var line: i64 = 1; var col: i64 = 1;
        for i in s.text_start..t.start {
            if p.text[i] == 10 { line += 1; col = 1; } else { col += 1; }
        }
        out.push(':'); out.format(line); out.push(':'); out.format(col);
    } else {
        out.append("<source>");
    }
}
fn push_instantiation(p: Program&, decl_node: i64, call_token: i64) {
    let site = InstantiationSite { decl_node: decl_node, call_token: call_token };
    if p.instantiation_depth < p.instantiation_stack.len { p.instantiation_stack[p.instantiation_depth] = site; }
    else { p.instantiation_stack.push(site); }
    p.instantiation_depth += 1;
}
fn pop_instantiation(p: Program&) {
    if p.instantiation_depth > 0 { p.instantiation_depth -= 1; }
}
fn diagnose_at(p: Program&, source: i64, start: i64, end: i64, message: const u8[:]) {
    var full: u8[>..] = [];
    full.append(message);
    if p.instantiation_depth > 0 {
        var shown: i64 = 0;
        var prev_tok: i64 = -1;
        var idx = p.instantiation_depth;
        while idx > 0 && shown < 8 {
            idx -= 1;
            let frame = p.instantiation_stack[idx];
            let ctok = frame.call_token;
            if ctok < 0 || ctok >= p.tokens.len || ctok == prev_tok { continue; }
            let ct = p.tokens[ctok];
            if ct.source == source && ct.start == start { continue; }
            prev_tok = ctok;
            full.append("\n  note: while instantiating ");
            var named = false;
            var is_type = false;
            if frame.decl_node >= 0 && frame.decl_node < p.nodes.len {
                let dn_kind = p.nodes[frame.decl_node].kind;
                let dn_tok = p.nodes[frame.decl_node].token;
                if dn_kind == N_STRUCT || dn_kind == N_ENUM { is_type = true; }
                if dn_kind == N_FUNCTION_VALUE {
                    full.append("function value"); named = true;
                } else if dn_tok >= 0 && dn_tok < p.tokens.len && p.tokens[dn_tok].kind == T_IDENT {
                    full.push('`'); full.append(token_text(p, dn_tok)); full.push('`');
                    named = true;
                }
            }
            if !named { full.append("declaration"); }
            if is_type { full.append(" referenced at "); } else { full.append(" called from "); }
            format_token_location(p, ctok, full);
            shown += 1;
        }
    }
    record_diagnostic(p, p.diagnostics, source, start, end, full, 1);
}
// Each destination owns an open-addressed index into its ordered diagnostics.
// Rebuild on growth or after a speculative pass truncates the destination.
fn diagnostic_slot(source: i64, start: i64, message: const u8[:], mask: i64) -> i64 {
    let _, hash = ident_hash_pack(message);
    return ((hash) ^ (start * 65537) ^ (source * 16777619)) & mask;
}
fn diagnostic_duplicate(p: Program&, dest: const Diagnostic[:], slots: i32[>..]&, indexed: i64&,
                        source: i64, start: i64, message: const u8[:]) -> bool {
    if indexed != dest.len || (dest.len + 1) * 2 > slots.len {
        var size = 16;
        while size < (dest.len + 1) * 2 { size *= 2; }
        for i in 0..slots.len { slots[i] = -1; }
        while slots.len < size { slots.push(-1); }
        size = slots.len;
        for d, i in dest {
            var slot = diagnostic_slot(d.source, d.start, p.messages[d.message_start..d.message_start + d.message_len], size - 1);
            while slots[slot] >= 0 { slot = (slot + 1) & (size - 1); }
            slots[slot] = i as i32;
        }
        indexed = dest.len;
    }
    let mask = slots.len - 1;
    var slot = diagnostic_slot(source, start, message, mask);
    while slots[slot] >= 0 {
        let d = dest[slots[slot]];
        if d.source == source && d.start == start &&
           same_bytes(p.messages[d.message_start..d.message_start + d.message_len], message) { return true; }
        slot = (slot + 1) & mask;
    }
    slots[slot] = dest.len as i32;
    indexed += 1;
    return false;
}
fn diagnostic_location(p: Program&, source: i64, start: i64) -> i64, i64 {
    if source < 0 || source >= p.sources.len { return 1, 1; }
    let s = p.sources[source];
    if start < s.text_start { return 1, 1; }
    let index: DiagnosticIndex& = p.diag_index;
    while index.sources.len <= source { index.sources.push(DiagnosticLines {}); }
    if index.sources[source].count == 0 {
        let first = index.lines.len;
        index.lines.push(s.text_start);
        let end = s.text_start + s.text_len;
        var i = s.text_start;
        // Eight bytes at a time: a zero byte of `other` is a newline, and its top bit survives below.
        while i + 8 <= end {
            let other = hash_le64(p.text, i) ^ 0x0A0A0A0A0A0A0A0A;
            var found = ~(((other & 0x7F7F7F7F7F7F7F7F) + 0x7F7F7F7F7F7F7F7F) | other | 0x7F7F7F7F7F7F7F7F);
            while found != 0 {
                index.lines.push(i + (ctz(found) >> 3) + 1);
                found &= found - 1;
            }
            i += 8;
        }
        while i < end { if p.text[i] == 10 { index.lines.push(i + 1); } i++; }
        index.sources[source] = DiagnosticLines { start: first, count: index.lines.len - first };
    }
    let entry = index.sources[source];
    var lo = entry.start; var hi = lo + entry.count;
    while lo + 1 < hi {
        let mid = (lo + hi) / 2;
        if index.lines[mid] <= start { lo = mid; } else { hi = mid; }
    }
    return lo - entry.start + 1, start - index.lines[lo] + 1;
}
fn record_diagnostic(p: Program&, dest: Diagnostic[>..]&, source: i64, start: i64, end: i64, message: const u8[:], severity: i64) {
    if severity == 0 {
        if diagnostic_duplicate(p, dest, p.diag_index.warnings, p.diag_index.warning_count, source, start, message) { return; }
    } else {
        if diagnostic_duplicate(p, dest, p.diag_index.errors, p.diag_index.error_count, source, start, message) { return; }
    }
    // A thread's warnings get their lines when they are given again (check_replay).
    var line = 0; var column = 0;
    if !types_shared(p) { let at_line, at_column = diagnostic_location(p, source, start); line = at_line; column = at_column; }
    let at = p.messages.len;
    p.messages.append(message);
    dest.push(Diagnostic { source: source, start: start, end: end,
        line: line, column: column, message_start: at, message_len: message.len, severity: severity });
}
fn diagnose(p: Program&, token: i64, message: const u8[:]) {
    if token >= 0 && token < p.tokens.len {
        let t = p.tokens[token];
        diagnose_at(p, t.source, t.start, t.end, message);
    } else { diagnose_at(p, 0, 0, 0, message); }
}
fn warn_at(p: Program&, source: i64, start: i64, end: i64, message: const u8[:]) {
    record_diagnostic(p, p.warnings, source, start, end, message, 0);
}
fn warn(p: Program&, token: i64, message: const u8[:]) {
    if token >= 0 && token < p.tokens.len {
        let t = p.tokens[token];
        warn_at(p, t.source, t.start, t.end, message);
    } else { warn_at(p, 0, 0, 0, message); }
}
// Whether a node comes from a library module (resolved through --stdlib).
// Unreached library functions are neither prepared nor checked.
inline fn library_node(p: Program&, node: i64) -> bool {
    let token = p.nodes[node].token;
    return token >= 0 && token < p.tokens.len && (p.tokens[token].flags & TOK_LIB) != 0;
}
inline fn library_token(p: Program&, token: i64) -> bool {
    return token >= 0 && token < p.tokens.len && (p.tokens[token].flags & TOK_LIB) != 0;
}
// The token whose line a failed check at node reports: its own, or, for a
// library node an inline copied into the program's code, the program's call.
fn location_token(p: Program&, node: i64) -> i64 {
    if node < 0 || node >= p.nodes.len { return -1; }
    let token = p.nodes[node].token;
    let share = p.share;
    if share != null {
        if node < share.nodes.start || share.sites[node] == 0 { return token; }
        return share.sites[node] - 1;
    }
    if p.inline_sites.len == 0 || node < p.inline_sites[0].first || !library_token(p, token) { return token; }
    var low = 0; var high = p.inline_sites.len;
    while low < high {
        let middle = (low + high) / 2;
        if p.inline_sites[middle].first <= node { low = middle + 1; } else { high = middle; }
    }
    if low > 0 && node < p.inline_sites[low - 1].end { return p.inline_sites[low - 1].site; }
    return token;
}
// Code generation scratch on function nodes: the function takes the place
// where the program called the standard library as a hidden last parameter
// (upstream SpecInfo::located, 52282722). A failed check on one of its own
// library lines reports there, and its calls from those lines pass it on.
// Located are every checked function of a --stdlib module but its externs,
// and the location_extern externs wherever declared; not exports, main,
// thread functions or functions a function value names, which their callers
// reach without a location.
let F_LOCATED: i64 = 288230376151711744;
// The runtime entry points that report a failure where the program called
// the library (upstream SFunction::takesloc): the slice pool's span tree.
fn external_name(p: Program&, function: i64) -> u8[:] {
    let n: const Node& = p.nodes[function];
    if n.integer >= 0 && n.integer < p.tokens.len && p.tokens[n.integer].kind == T_STRLIT {
        let t = p.tokens[n.integer]; return p.text[t.text_start..t.text_start + t.text_len];
    }
    return token_text(p, n.token);
}
recursive fn type_has_field_defaults(p: Program&, type_id: i64) -> bool {
    let t: const Type& = p.types[type_id];
    if t.kind == TY_ARRAY { return t.array_kind == A_FIXED && t.count > 0 && type_has_field_defaults(p, t.element); }
    if t.kind == TY_ENUM && t.declaration >= 0 {
        let first = p.nodes[t.declaration].first; return first >= 0 && type_has_field_defaults(p, p.nodes[first].type_id);
    }
    if t.kind != TY_STRUCT || t.declaration < 0 { return false; }
    var field = p.nodes[t.declaration].first;
    while field >= 0 {
        let n: const Node& = p.nodes[field];
        if (n.flags & F_PAD) == 0 && (n.right >= 0 || type_has_field_defaults(p, n.type_id)) { return true; }
        field = n.next;
    }
    return false;
}
fn location_extern(p: Program&, function: i64) -> bool {
    let name = external_name(p, function);
    return same_bytes(name, "gs_slice_pool_place") || same_bytes(name, "gs_slice_pool_free") ||
        same_bytes(name, "gs_slice_pool_regrow") || same_bytes(name, "gs_slice_pool_trim");
}

// Code generation scratch on function nodes: the function is used as a
// first-class function value.
let F_VALUE_USED: i64 = 1152921504606846976;

// Code generation scratch on function nodes: a call to the function may
// leave through a nonlocal return in flight (mark_unwinding_functions).
let F_UNWINDS: i64 = 576460752303423488;
// Whether a function may be left by a return through it (§7.9): it holds a
// return to another function, or calls a function that may be, directly,
// through dispatch or through a function-typed value. Returns whether any
// emitted function holds a `defer` (§6.6) and any may be left so: only then
// do defer bodies run on the propagation path of such a return. With
// `without_defers`, marks the functions even where no `defer` is held and
// returns whether any may be left.
fn mark_unwinding_functions(p: Program&, without_defers: bool = false) -> bool {
    var functions: i64[>..] = [];
    for id in 0..p.nodes.len {
        let n: const Node& = p.nodes[id];
        if n.kind != N_FUNCTION && n.kind != N_FUNCTION_VALUE { continue; }
        p.nodes[id].flags &= ~F_UNWINDS;
        if (n.flags & (F_CHECKED | F_GENERIC)) == F_CHECKED && n.right >= 0 { functions.push(id); }
    }
    return mark_unwinding_among(p, functions[..], without_defers);
}
// The same for a known list of functions, which holds every function that
// will be emitted and none that is generic.
fn mark_unwinding_among(p: Program&, functions: const i64[:], without_defers: bool = false) -> bool {
    var defers = false; var sites = false;
    for function in functions { p.nodes[function].flags &= ~F_UNWINDS; }
    for n in p.nodes {
        if (n.flags & F_CHECKED) != 0 && (n.kind == N_DEFER || n.kind == N_ASSIGN && n.integer == T_ASSIGN) { defers = true; break; }
    }
    if !defers && !without_defers { return false; }
    // One walk of each body notes the functions it calls. Marking then follows
    // those lists until nothing changes, without walking a body again.
    var callees: i32[>..] = []; var starts: i64[>..] = []; var by_value: i64[>..] = [];
    var work: i64[>..] = [];
    for function in functions {
        starts.push(callees.len);
        let root = p.nodes[function].right; var unwinds = false; var value_call = false;
        work.clear(); if root >= 0 { work.push(root); }
        while work.len > 0 && !unwinds {
            let id = work.pop();
            let n: const Node& = p.nodes[id];
            if id != root && n.next >= 0 { work.push(n.next); }
            let kind = n.kind;
            if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_IMPORT || kind == N_STRUCT || kind == N_ENUM || kind == N_ALIAS || kind == N_PATTERN { continue; }
            if kind == N_RETURN && n.symbol >= 0 && n.symbol < p.symbols.len && p.symbols[n.symbol].node != function { unwinds = true; }
            if kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
                var arm = n.third;
                while arm >= 0 {
                    let symbol = p.nodes[arm].symbol;
                    if symbol >= 0 && p.symbols[symbol].node >= 0 { callees.push(p.symbols[symbol].node); }
                    arm = p.nodes[arm].next;
                }
            } else if kind == N_CALL && n.symbol >= 0 {
                let callee: const Symbol& = p.symbols[n.symbol];
                if (callee.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && callee.node >= 0 { callees.push(callee.node); }
            } else if kind == N_CALL { value_call = true; }
            if n.first >= 0 { work.push(n.first); }
            if n.left >= 0 { work.push(n.left); }
            if n.right >= 0 { work.push(n.right); }
            if n.third >= 0 { work.push(n.third); }
        }
        if unwinds { p.nodes[function].flags |= F_UNWINDS; sites = true; }
        else if value_call { by_value.push(function); }
    }
    if !sites { return false; }
    starts.push(callees.len);
    // A function-typed value may be any function, so one that may be left is enough.
    for function in by_value { p.nodes[function].flags |= F_UNWINDS; }
    var changed = true;
    while changed {
        changed = false;
        for function, i in functions {
            if (p.nodes[function].flags & F_UNWINDS) != 0 { continue; }
            for callee in callees[starts[i]..starts[i + 1]] {
                if (p.nodes[callee].flags & F_UNWINDS) != 0 { p.nodes[function].flags |= F_UNWINDS; changed = true; break; }
            }
        }
    }
    return sites;
}
// A root struct: independently stored fields under one owner, never a
// fixed-size value (upstream docs/design/root_structs.md, SC_ROOT).
fn root_struct_type(p: const Program&, ty: i64) -> bool {
    if ty < 0 { return false; }
    let t: const Type& = p.types[ty];
    return t.kind == TY_STRUCT && t.declaration >= 0 && p.nodes[t.declaration].kind == N_STRUCT && (p.nodes[t.declaration].flags & F_ROOT) != 0;
}
// Entries are stable by key even when a node is replaced. Only F_HAS_EXTRA
// makes its current entry live. Negative keys preserve checker syntax snapshots.
inline fn node_extra_bucket(id: i64, mask: i64) -> i64 {
    let hash = (id as! u64) * 11400714819323198485;
    return ((hash ^ (hash >> 32)) as! i64) & mask;
}
fn node_extra_slot(p: const Program&, id: i64) -> i64 {
    let mask = p.node_extra_slots.len - 1;
    var slot = node_extra_bucket(id, mask);
    loop {
        let entry = p.node_extra_slots[slot];
        if entry == 0 || p.node_extras[entry - 1].node == id { return slot; }
        slot = (slot + 1) & mask;
    }
}
fn node_extra_get(p: const Program&, id: i64) -> const NodeExtra& {
    if id >= 0 && id < p.node_extra_direct.len {
        let entry = p.node_extra_direct[id];
        if entry != 0 { return p.node_extras[entry - 1]; }
    }
    return p.node_extras[p.node_extra_slots[node_extra_slot(p, id)] - 1];
}
fn gp_grow_symbols(arr: Symbol[>..]&, new_len: i64) { while arr.len < new_len { arr.push(Symbol {}); } }
fn gp_grow_extras(arr: NodeExtra[>..]&, new_len: i64) { while arr.len < new_len { arr.push(NodeExtra {}); } }
fn gp_grow_i32(arr: i32[>..]&, new_len: i64) { while arr.len < new_len { arr.push(0); } }
fn gp_grow_fn_lists(arr: CheckFnLists[>..]&, new_len: i64) { while arr.len < new_len { arr.push(CheckFnLists {}); } }
let ORDER_MADE: i64 = 0; // the function was made for a use
let ORDER_NESTED: i64 = 1; // it was declared inside a function whose nodes existed
let ORDER_COPIED: i64 = 3; // a const for made it: with its node instead of its symbol
let ORDER_ENTERED: i64 = 2; // its check began, which parses its body
// The entry of root_symbols that belongs to a symbol's own number.
let ROOT_SYMBOL_SHIFT: i64 = 9;
// While functions are checked, a table grows whenever a thread's next block is
// beyond its end. It stays in place, so the other threads can go on reading it.
fn share_grow_nodes(p: Program&, columns: CheckColumns&, stop: i64) {
    if p.nodes.len >= stop { return; }
    gp_pool_lock(0);
    if p.nodes.len < stop {
        let len = stop + stop / 2;
        gp_grow_i32(p.node_extra_direct, len); gp_grow_i32(columns.root_nodes, len); gp_grow_nodes(p.nodes, len);
    }
    gp_pool_unlock(0);
}
fn share_grow_symbols(p: Program&, columns: CheckColumns&, stop: i64) {
    if p.symbols.len >= stop { return; }
    gp_pool_lock(0);
    if p.symbols.len < stop {
        let len = stop + stop / 2;
        gp_grow_i32(columns.variable_lookup, len); gp_grow_i32(columns.root_symbols, len + ROOT_SYMBOL_SHIFT);
        gp_grow_i32(columns.link_scopes, len); gp_grow_i32(columns.name_hashes, len);
        gp_grow_fn_lists(columns.fn_lists, len); gp_grow_i32(columns.reparse_body_tok, len); gp_grow_i32(columns.reparse_body_node, len);
        gp_grow_symbols(p.symbols, len);
    }
    gp_pool_unlock(0);
}
fn share_grow_extras(p: Program&, stop: i64) {
    if p.node_extras.len >= stop { return; }
    gp_pool_lock(0);
    if p.node_extras.len < stop { gp_grow_extras(p.node_extras, stop + stop / 2); }
    gp_pool_unlock(0);
}
fn share_take_symbols(p: Program&, share: TableShare&) {
    share_take(share.symbols, share.worker, share.workers);
    let columns = share.check; if columns == null { return; }
    share_grow_symbols(p, columns, share.symbols.stop);
    for id in share.symbols.at..share.symbols.stop {
        columns.variable_lookup[id] = -1; columns.root_symbols[id + ROOT_SYMBOL_SHIFT] = -1; columns.link_scopes[id] = -1;
        columns.reparse_body_tok[id] = -1; columns.reparse_body_node[id] = -1; columns.fn_lists[id] = CheckFnLists {};
    }
}
fn share_take(c: ShareCursor&, worker: i64, workers: i64) {
    c.at = c.start + (c.blocks * workers + worker) * c.size;
    c.stop = c.at + c.size; c.blocks++;
    assert(c.stop <= c.limit);
}
// Whether a thread's part has room for one more inlined body.
fn share_has_room(c: const ShareCursor&, workers: i64) -> bool {
    return c.start + (c.blocks + 4) * workers * c.size <= c.limit;
}
fn share_blank_nodes(p: Program&, share: const TableShare&, first: i64, stop: i64) {
    for id in first..stop { p.nodes[id] = Node {}; }
}
fn share_clear_nodes(p: Program&, share: TableShare&, first: i64, stop: i64) {
    let columns = share.check;
    if columns != null {
        share_grow_nodes(p, columns, stop);
        for id in first..stop { columns.root_nodes[id] = -1; }
        for id in first..stop { p.node_extra_direct[id] = 0; }
        return;
    }
    for id in first..stop { share.sites[id] = 0; }
    for id in first..stop { share.states[id] = 0; }
    for id in first..stop { p.node_extra_direct[id] = 0; }
}
// Start a new block unless `count` consecutive nodes still fit.
fn share_reserve_nodes(p: Program&, share: TableShare&, count: i64) {
    if share.nodes.stop - share.nodes.at >= count { return; }
    share_blank_nodes(p, share, share.nodes.at, share.nodes.stop);
    share_take(share.nodes, share.worker, share.workers);
    share_clear_nodes(p, share, share.nodes.at, share.nodes.stop);
}
fn node_end(p: const Program&) -> i64 {
    let share = p.share;
    if share != null { return share.nodes.at; }
    return p.nodes.len;
}
fn add_node(p: Program&, node: Node) -> i64 {
    let share = p.share;
    if share != null {
        share_reserve_nodes(p, share, 1);
        let id = share.nodes.at; share.nodes.at++;
        p.nodes[id] = node;
        return id;
    }
    let id = p.nodes.len; p.nodes.push(node);
    return id;
}
fn add_symbol(p: Program&, symbol: Symbol) -> i64 {
    let share = p.share;
    if share != null {
        if share.symbols.at == share.symbols.stop { share_take_symbols(p, share); }
        let id = share.symbols.at; share.symbols.at++;
        p.symbols[id] = symbol;
        return id;
    }
    let id = p.symbols.len; p.symbols.push(symbol);
    return id;
}
fn add_extra(p: Program&, extra: NodeExtra) -> i64 {
    let share = p.share;
    if share != null {
        if share.extras.at == share.extras.stop {
            share_take(share.extras, share.worker, share.workers);
            if share.check != null { share_grow_extras(p, share.extras.stop); }
        }
        let id = share.extras.at; share.extras.at++;
        p.node_extras[id] = extra;
        return id;
    }
    let id = p.node_extras.len; p.node_extras.push(extra);
    return id;
}
fn node_extra_slots_grow(p: Program&, size: i64) {
    for i in 0..p.node_extra_slots.len { p.node_extra_slots[i] = 0; }
    while p.node_extra_slots.len < size { p.node_extra_slots.push(0); }
    for extra, i in p.node_extras {
        if extra.node < 0 { p.node_extra_slots[node_extra_slot(p, extra.node)] = (i + 1) as i32; }
    }
}
fn node_extra_index(p: Program&, id: i64) -> i64 {
    if id >= 0 {
        if id < p.node_extra_direct.len {
            let entry = p.node_extra_direct[id];
            if entry != 0 { return entry - 1; }
        } else {
            var cap = p.nodes.len;
            if cap <= id { cap = id + 1; }
            if cap < p.node_extra_direct.len * 2 { cap = p.node_extra_direct.len * 2; }
            if cap < 64 { cap = 64; }
            var zeros: i32[1024] = [0; 1024];
            while p.node_extra_direct.len < cap {
                var chunk = cap - p.node_extra_direct.len;
                if chunk > 1024 { chunk = 1024; }
                p.node_extra_direct.append(zeros[..chunk]);
            }
        }
        let index = add_extra(p, NodeExtra { node: id as i32 });
        p.node_extra_direct[id] = (index + 1) as i32;
        return index;
    }
    if p.node_extra_slots.len > 0 {
        let entry = p.node_extra_slots[node_extra_slot(p, id)];
        if entry != 0 { return entry - 1; }
    }
    let share = p.share;
    if share != null {
        // Only the checker's threads add to this table, under a lock and while it has room.
        // Otherwise the work is done again without threads.
        let columns = share.check;
        if columns == null || columns.extra_neg * 2 >= p.node_extra_slots.len { share.full = true; return add_extra(p, NodeExtra {}); }
        let index = add_extra(p, NodeExtra { node: id as i32 });
        p.node_extra_slots[node_extra_slot(p, id)] = (index + 1) as i32;
        columns.extra_neg++; return index;
    }
    if p.node_extra_neg * 2 >= p.node_extra_slots.len { node_extra_slots_grow(p, if p.node_extra_slots.len == 0 { 32 } else { p.node_extra_slots.len * 2 }); }
    let index = p.node_extras.len;
    p.node_extra_slots[node_extra_slot(p, id)] = (index + 1) as i32;
    p.node_extras.push(NodeExtra { node: id as i32 });
    p.node_extra_neg += 1;
    return index;
}
fn node_extra_put(p: Program&, id: i64, extra: NodeExtra) {
    let index = node_extra_index(p, id);
    p.node_extras[index] = extra;
    p.node_extras[index].node = id as i32;
}
fn node_extra_ensure(p: Program&, id: i64) -> i64 {
    let index = node_extra_index(p, id);
    if (p.nodes[id].flags & F_HAS_EXTRA) == 0 {
        p.node_extras[index] = NodeExtra { node: id as i32 };
        p.nodes[id].flags |= F_HAS_EXTRA;
    }
    return index;
}
recursive fn node_copy_extra_slow(p: Program&, dest: i64, source: i64) {
    let extra = node_extra_get(p, source);
    node_extra_put(p, dest, extra);
}
inline fn node_copy_extra(p: Program&, dest: i64, source: i64, flags: i64) {
    if (flags & F_HAS_EXTRA) != 0 && dest != source { node_copy_extra_slow(p, dest, source); }
}
inline fn node_copy(p: Program&, dest: i64, source: i64) {
    let value = p.nodes[source];
    node_copy_extra(p, dest, source, value.flags);
    p.nodes[dest] = value;
}
inline fn node_origin(p: const Program&, id: i64) -> i32 {
    if (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return -1; }
    return node_extra_get(p, id).origin;
}
inline fn set_node_origin(p: Program&, id: i64, value: i64) {
    if value == -1 && (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].origin = value as i32;
}
inline fn node_captures(p: const Program&, id: i64) -> i32 {
    if (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return -1; }
    return node_extra_get(p, id).captures;
}
inline fn set_node_captures(p: Program&, id: i64, value: i64) {
    if value == -1 && (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].captures = value as i32;
}
inline fn node_named_results(p: const Program&, id: i64) -> i32 {
    if (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return -1; }
    return node_extra_get(p, id).named_results;
}
inline fn set_node_named_results(p: Program&, id: i64, value: i64) {
    if value == -1 && (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].named_results = value as i32;
}
inline fn node_coerced_type(p: const Program&, id: i64) -> i32 {
    if (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return -1; }
    return node_extra_get(p, id).coerced_type;
}
inline fn set_node_coerced_type(p: Program&, id: i64, value: i64) {
    if value == -1 && (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].coerced_type = value as i32;
}
inline fn node_expansion_binding(p: const Program&, id: i64) -> i32 {
    if !p.has_expansion_bindings || (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return -1; }
    return node_extra_get(p, id).expansion_binding;
}
inline fn set_node_expansion_binding(p: Program&, id: i64, value: i64) {
    if value == -1 && (p.nodes[id].flags & F_HAS_EXTRA) == 0 { return; }
    if value != -1 { p.has_expansion_bindings = true; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].expansion_binding = value as i32;
}
// Most aux values are IDs or ordinals. Layout offsets and explicit
// padding counts may also exceed i32 on the native and memory64 targets.
let NODE_WIDE_AUX: i64 = -2147483648;
inline fn node_layout_aux(p: const Program&, id: i64, aux: i32) -> i64 {
    if aux != NODE_WIDE_AUX { return aux; }
    return node_extra_get(p, id).wide_aux;
}
inline fn set_node_layout_aux(p: Program&, id: i64, value: i64) {
    if value > NODE_WIDE_AUX && value <= 2147483647 { p.nodes[id].aux = value as i32; return; }
    let index = node_extra_ensure(p, id);
    p.node_extras[index].wide_aux = value;
    p.nodes[id].aux = NODE_WIDE_AUX as i32;
}

// This table only records synthetic spellings appended outside their source.
// Their legacy IR column is inherited from the token that they replace.
fn remember_token_column(p: Program&, at: i64) {
    let column = token_column(p, at);
    p.token_columns.push(TokenColumn { token: p.tokens.len as i32, column: column as i32 });
}
fn token_column(p: const Program&, token: i64) -> i64 {
    let t: const Token& = p.tokens[token];
    let source: const Source& = p.sources[t.source];
    if t.end > source.text_start + source.text_len {
        var low = 0; var high = p.token_columns.len;
        while low < high {
            let mid = (low + high) / 2;
            if p.token_columns[mid].token < token { low = mid + 1; }
            else { high = mid; }
        }
        if low < p.token_columns.len && p.token_columns[low].token == token { return p.token_columns[low].column; }
    }
    // The error token for an unclosed block comment used the EOF column.
    let start: i64 = if t.kind == T_EOF { t.end } else { t.start };
    var at = start;
    while at > source.text_start && p.text[at - 1] != 10 { at--; }
    return start - at + 1;
}

fn new_node(p: Program&, kind: i64, token: i64) -> i64 {
    return add_node(p, Node { kind: kind as i32, token: token as i32 });
}
fn append_child(p: Program&, parent: i64, child: i64) {
    if child < 0 { return; }
    let pnode: Node& = p.nodes[parent];
    let tail = pnode.last;
    if tail < 0 { pnode.first = child as i32; }
    else { p.nodes[tail].next = child as i32; }
    var last = child;
    var nxt = p.nodes[last].next;
    while nxt >= 0 { last = nxt; nxt = p.nodes[last].next; }
    pnode.last = last as i32;
}
fn add_token(p: Program&, token: Token) -> i64 {
    let shared = types_shared(p); if shared { gp_pool_lock(0); }
    let id = p.tokens.len; p.tokens.push(token);
    if shared { gp_pool_unlock(0); }
    return id;
}
// Add a string literal's token with its text, which can also be its place in the source.
fn add_text_token(p: Program&, like: Token, text: const u8[:], own_place: bool = false) -> i64 {
    var token = like;
    let shared = types_shared(p); if shared { gp_pool_lock(0); }
    token.text_start = p.text.len as i32; token.text_len = text.len as i32; p.text.append(text);
    if own_place { token.start = token.text_start; token.end = p.text.len as i32; }
    let id = p.tokens.len; p.tokens.push(token);
    if shared { gp_pool_unlock(0); }
    return id;
}
inline fn types_shared(p: const Program&) -> bool {
    let share = p.share;
    return share != null && share.check != null;
}
// Types that threads add at the same time are told apart by their fields alone:
// one that another thread has just added is found again.
fn add_type_shared(p: Program&, ty: Type) -> i64 {
    let hash = type_hash(ty.kind, ty.element, ty.count, ty.flags, ty.declaration);
    let bucket = hash & (p.type_buckets.len - 1);
    gp_pool_lock(0);
    if ty.kind != TY_ARRAY || ty.element >= 0 {
        var at = p.type_buckets[bucket].head;
        while at >= 0 {
            if type_identical(p.types[at], ty) { gp_pool_unlock(0); return at; }
            at = p.type_links[at].next;
        }
    }
    let id = p.types.len; p.types.push(ty); p.type_links.push(TypeLink { next: -1, hash: hash });
    gp_pool_fence();
    type_link(p, id);
    gp_pool_unlock(0);
    return id;
}
fn type_identical(c: const Type&, copy: const Type&) -> bool {
    return c.kind == copy.kind && c.element == copy.element && c.count == copy.count &&
        c.declaration == copy.declaration && c.first == copy.first && c.flags == copy.flags &&
        c.name_token == copy.name_token && c.size == copy.size && c.align == copy.align &&
        c.array_kind == copy.array_kind && c.storage == copy.storage &&
        c.length_storage == copy.length_storage &&
        c.pool == copy.pool && c.index_type == copy.index_type &&
        c.prefix == copy.prefix && c.tail == copy.tail &&
        c.arguments == copy.arguments && c.length_explicit == copy.length_explicit;
}
fn add_type(p: Program&, ty: Type) -> i64 {
    if (ty.flags & TF_LINEAR) != 0 || ty.holds_linear { p.any_linear_type = true; }
    if types_shared(p) { return add_type_shared(p, ty); }
    let id = p.types.len; p.types.push(ty); return id;
}
// The compile-time length of the fixed-size global array an index or bound
// type names, or -1 when it names a resizable one.
fn type_index_length(p: const Program&, ty: i64) -> i64 {
    if ty < 0 { return -1; }
    let t: const Type& = p.types[ty];
    if t.kind != TY_INT || t.index_type < 0 || t.pool < 0 || t.pool >= p.symbols.len { return -1; }
    let array = p.symbols[t.pool].type_id;
    if array < 0 || p.types[array].kind != TY_ARRAY || p.types[array].array_kind != A_FIXED { return -1; }
    return p.types[array].count;
}
inline fn type_is_linear(p: const Program&, ty: i64) -> bool {
    return p.any_linear_type && ty > TYPE_STRING && ty < p.types.len && (p.types[ty].flags & TF_LINEAR) != 0;
}
inline fn type_holds_linear(p: const Program&, ty: i64) -> bool {
    if !p.any_linear_type || ty <= TYPE_STRING { return false; }
    return type_holds_linear_slow(p, ty);
}
recursive fn type_holds_linear_slow(p: const Program&, ty: i64) -> bool {
    if ty < 0 || ty >= p.types.len { return false; }
    let t: const Type& = p.types[ty];
    if (t.flags & TF_LINEAR) != 0 { return true; }
    if t.kind == TY_STRUCT {
        if t.holds_linear { return true; }
        if t.declaration >= 0 && t.declaration < p.nodes.len {
            let canonical = p.nodes[t.declaration].type_id as i64;
            if canonical >= 0 && canonical < p.types.len && p.types[canonical].holds_linear { return true; }
        }
        return false;
    }
    if t.kind == TY_ARRAY { return t.element >= 0 && type_holds_linear_slow(p, t.element); }
    return false;
}
fn type_linear_tracked(p: const Program&, ty: i64) -> bool {
    if ty < 0 || ty >= p.types.len { return false; }
    let t: const Type& = p.types[ty];
    if (t.flags & TF_LINEAR) != 0 { return true; }
    return t.kind == TY_STRUCT && !root_struct_type(p, ty) && type_holds_linear(p, ty);
}
fn type_linear_emptyable(p: const Program&, ty: i64) -> bool {
    if ty < 0 || ty >= p.types.len { return false; }
    let t: const Type& = p.types[ty];
    if (t.flags & TF_LINEAR) != 0 {
        return t.kind == TY_SLICE || (t.kind == TY_REF && (t.flags & TF_OPTIONAL) != 0);
    }
    return t.kind == TY_STRUCT && !root_struct_type(p, ty) && type_holds_linear(p, ty);
}
fn type_linear_pointee(p: const Program&, ty: i64) -> i64 {
    if ty < 0 || ty >= p.types.len { return -1; }
    var cur = ty;
    if p.types[cur].kind == TY_REF && p.types[cur].length_storage < 0 { cur = p.types[cur].element; }
    if cur < 0 || cur >= p.types.len || p.types[cur].kind != TY_STRUCT || root_struct_type(p, cur) { return -1; }
    if type_holds_linear(p, cur) { return cur; }
    return -1;
}
fn type_set_linear(p: Program&, ty: i64, on: bool) -> i64 {
    if ty < 0 || ty >= p.types.len { return ty; }
    let target = if on { p.types[ty].flags | TF_LINEAR } else { p.types[ty].flags & ~TF_LINEAR };
    if p.types[ty].flags == target { return ty; }
    var copy = p.types[ty]; copy.flags = target;
    return intern_type(p, copy);
}
inline fn type_borrowed_of(p: Program&, ty: i64) -> i64 {
    return type_set_linear(p, ty, false);
}
// Type lookups find the lowest type ID whose fields match, as a scan of the
// whole table would, through buckets hashed over kind, element, count, flags
// and, except for arrays, declaration. Chains keep ascending ID order.
// Types are indexed lazily, whoever appended them; a change to one of those
// fields of an existing type must be followed by type_reindex.
fn type_hash(kind: i64, element: i64, count: i64, flags: i64, declaration: i64) -> i64 {
    var h: u64 = 1469598103934665603;
    var d = declaration; if kind == TY_ARRAY { d = -1; }
    h = (h ^ (kind as! u64)) * 1099511628211; h ^= h >> 29;
    h = (h ^ (element as! u64)) * 1099511628211; h ^= h >> 29;
    h = (h ^ (count as! u64)) * 1099511628211; h ^= h >> 29;
    h = (h ^ (flags as! u64)) * 1099511628211; h ^= h >> 29;
    h = (h ^ (d as! u64)) * 1099511628211; h ^= h >> 29;
    return (h >> 1) as i64;
}
fn type_hash_of(p: Program&, id: i64) -> i64 {
    let t: const Type& = p.types[id];
    return type_hash(t.kind, t.element, t.count, t.flags, t.declaration);
}
fn type_link(p: Program&, id: i64) {
    let bucket = p.type_links[id].hash & (p.type_buckets.len - 1);
    p.type_links[id].next = -1;
    let tail = p.type_buckets[bucket].tail;
    if tail < 0 { p.type_buckets[bucket].head = id; p.type_buckets[bucket].tail = id; return; }
    if tail < id { p.type_links[tail].next = id; p.type_buckets[bucket].tail = id; return; }
    // A reindexed type goes back to its place in ID order.
    var previous = -1; var at = p.type_buckets[bucket].head;
    while at >= 0 && at < id { previous = at; at = p.type_links[at].next; }
    p.type_links[id].next = at;
    if previous < 0 { p.type_buckets[bucket].head = id; } else { p.type_links[previous].next = id; }
}
fn type_index_sync(p: Program&) {
    if types_shared(p) { return; }
    if p.type_indexed == p.types.len { return; }
    // At most one type per bucket on average.
    if p.type_buckets.len < p.types.len {
        var size: i64 = 1024; while size < 2 * p.types.len { size <<= 1; }
        p.type_buckets.clear(); p.type_buckets.resize(size, TypeBucket {});
        for id in 0..p.type_indexed { type_link(p, id); }
    }
    while p.type_indexed < p.types.len {
        let id = p.type_indexed;
        p.type_links.push(TypeLink { next: -1, hash: type_hash_of(p, id) });
        type_link(p, id); p.type_indexed += 1;
    }
}
// The first type that may have these fields; follow type_links[id].next.
fn type_find(p: Program&, kind: i64, element: i64, count: i64, flags: i64, declaration: i64) -> i64 {
    type_index_sync(p);
    let id = p.type_buckets[type_hash(kind, element, count, flags, declaration) & (p.type_buckets.len - 1)].head;
    if types_shared(p) { gp_pool_read_fence(); }
    return id;
}
// Another thread may have added the next type just now: its fields, and the
// length of the table, are read after its ID.
inline fn type_next(p: const Program&, at: i64) -> i64 {
    let id = p.type_links[at].next;
    if types_shared(p) { gp_pool_read_fence(); }
    return id;
}
fn intern_type(p: Program&, copy: Type) -> i64 {
    var id = type_find(p, copy.kind, copy.element, copy.count, copy.flags, copy.declaration);
    while id >= 0 {
        let c: const Type& = p.types[id];
        if type_identical(c, copy) { return id; }
        id = type_next(p, id);
    }
    return add_type(p, copy);
}
fn type_reindex(p: Program&, id: i64) {
    if id < 0 { return; }
    if types_shared(p) { gp_pool_lock(0); type_move(p, id); gp_pool_unlock(0); }
    else if id < p.type_indexed { type_move(p, id); }
}
fn type_move(p: Program&, id: i64) {
    let hash = type_hash_of(p, id);
    if hash == p.type_links[id].hash { return; }
    let bucket = p.type_links[id].hash & (p.type_buckets.len - 1);
    var previous = -1; var at = p.type_buckets[bucket].head;
    while at >= 0 && at != id { previous = at; at = p.type_links[at].next; }
    if previous < 0 { p.type_buckets[bucket].head = p.type_links[id].next; } else { p.type_links[previous].next = p.type_links[id].next; }
    if p.type_buckets[bucket].tail == id { p.type_buckets[bucket].tail = previous; }
    p.type_links[id].hash = hash; type_link(p, id);
}
fn initialize_types(p: Program&) {
    add_type(p, Type { kind: TY_VOID as u8 });
    add_type(p, Type { size: 1, count: 1, kind: TY_BOOL as u8 });
    for bits in [8, 16, 32, 64] { add_type(p, Type { size: bits / 8, count: bits, kind: TY_INT as u8 }); }
    for bits in [8, 16, 32, 64] { add_type(p, Type { flags: TF_UNSIGNED, size: bits / 8, count: bits, kind: TY_INT as u8 }); }
    add_type(p, Type { size: 4, count: 32, kind: TY_FLOAT as u8 });
    add_type(p, Type { size: 8, count: 64, kind: TY_FLOAT as u8 });
    add_type(p, Type { flags: TF_CONST, size: p.pointer_bytes * 2, count: -1, align: p.pointer_bytes as i32,
                       element: TYPE_U8 as i32, kind: TY_SLICE as u8 });
}

recursive fn model_top_const_eq(p: const Program&, a: i64, b: i64, depth: i64 = 0) -> bool {
    if a == b { return true; }
    if a < 0 || b < 0 || depth > 64 { return false; }
    let x: const Type& = p.types[a]; let y: const Type& = p.types[b];
    if x.kind != y.kind { return false; }
    if x.kind == TY_INT {
        return x.count == y.count && x.storage == y.storage && x.pool == y.pool &&
            (x.index_type >= 0) == (y.index_type >= 0) &&
            (x.flags & (TF_UNSIGNED | F_BOUND_TYPE)) == (y.flags & (TF_UNSIGNED | F_BOUND_TYPE));
    }
    if x.kind == TY_FLOAT { return x.count == y.count; }
    if x.kind == TY_BOOL || x.kind == TY_VOID { return true; }
    if x.kind == TY_ARRAY {
        if x.array_kind != y.array_kind || x.count != y.count || x.length_storage != y.length_storage { return false; }
        return model_top_const_eq(p, x.element, y.element, depth + 1);
    }
    if x.kind == TY_REF {
        if x.length_storage != y.length_storage || x.pool != y.pool ||
           (x.flags & TF_OPTIONAL) != (y.flags & TF_OPTIONAL) { return false; }
        return model_top_const_eq(p, x.element, y.element, depth + 1);
    }
    if x.kind == TY_SLICE { return model_top_const_eq(p, x.element, y.element, depth + 1); }
    if x.kind == TY_STRUCT || x.kind == TY_ENUM { return x.declaration == y.declaration && x.pool == y.pool; }
    return false;
}

recursive fn model_may_same_type(p: const Program&, a: i64, b: i64, depth: i64 = 0) -> bool {
    if a == b { return true; }
    if a < 0 || b < 0 || depth > 64 { return false; }
    let x: const Type& = p.types[a]; let y: const Type& = p.types[b];
    let x_adt = x.kind == TY_ENUM || x.kind == TY_STRUCT && x.pool >= 0 && p.types[x.pool].kind == TY_ENUM;
    let y_adt = y.kind == TY_ENUM || y.kind == TY_STRUCT && y.pool >= 0 && p.types[y.pool].kind == TY_ENUM;
    if x_adt || y_adt {
        if !x_adt || !y_adt { return false; }
        if x.kind == TY_ENUM && y.kind == TY_ENUM { return x.declaration == y.declaration; }
        return true;
    }
    if x.kind != y.kind { return false; }
    if x.kind == TY_STRUCT { return x.declaration == y.declaration; }
    if x.kind == TY_INT {
        if x.storage != 0 || y.storage != 0 { return true; }
        return x.count == y.count && (x.flags & TF_UNSIGNED) == (y.flags & TF_UNSIGNED);
    }
    if x.kind == TY_FLOAT { return x.count == y.count; }
    if x.kind == TY_ARRAY {
        return x.array_kind == y.array_kind && model_may_same_type(p, x.element, y.element, depth + 1);
    }
    return true;
}

recursive fn model_may_hold_value_of(p: const Program&, ty: i64, of: i64, depth: i64 = 0) -> bool {
    if ty < 0 || of < 0 || depth > 64 { return false; }
    if model_may_same_type(p, ty, of) { return true; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_ARRAY { return model_may_hold_value_of(p, t.element, of, depth + 1); }
    var field = -1;
    if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 { field = p.nodes[t.declaration].first; }
    else if t.kind == TY_TUPLE { field = t.first; }
    while field >= 0 {
        let n: const Node& = p.nodes[field];
        if (n.flags & F_PAD) == 0 && model_may_hold_value_of(p, n.type_id, of, depth + 1) { return true; }
        field = n.next;
    }
    return false;
}

// Whether a value of type ty holds a self-relative link by value whose pointee
// may lie in a value of type `in_ty` (skipping any part equal to `skip`).
recursive fn model_links_into(p: const Program&, ty: i64, in_ty: i64, skip: i64 = -1, depth: i64 = 0) -> bool {
    if ty < 0 || in_ty < 0 || depth > 64 { return false; }
    if skip >= 0 && model_top_const_eq(p, ty, skip) { return false; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_REF {
        return t.length_storage >= 0 && t.pool < 0 &&
            (t.element == TYPE_U8 || model_may_hold_value_of(p, in_ty, t.element, 0));
    }
    if t.kind == TY_ARRAY { return model_links_into(p, t.element, in_ty, skip, depth + 1); }
    var field = -1;
    if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 { field = p.nodes[t.declaration].first; }
    else if t.kind == TY_TUPLE { field = t.first; }
    while field >= 0 {
        let n: const Node& = p.nodes[field];
        if (n.flags & F_PAD) == 0 && model_links_into(p, n.type_id, in_ty, skip, depth + 1) { return true; }
        field = n.next;
    }
    return false;
}

// Whether all-zero bytes are a valid value of type ty (no non-optional ref or index type).
recursive fn model_zero_is_value(p: const Program&, ty: i64, depth: i64 = 0) -> bool {
    if ty < 0 || depth > 64 { return true; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_REF { return (t.flags & TF_OPTIONAL) != 0; }
    if t.kind == TY_INT { return t.index_type < 0; }
    if t.kind == TY_FLOAT || t.kind == TY_BOOL || t.kind == TY_SLICE || t.kind == TY_VOID || t.kind == TY_FN { return true; }
    if t.kind == TY_ARRAY { return t.array_kind != A_FIXED || model_zero_is_value(p, t.element, depth + 1); }
    var field = -1;
    if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 { field = p.nodes[t.declaration].first; }
    else if t.kind == TY_TUPLE { field = t.first; }
    while field >= 0 {
        let n: const Node& = p.nodes[field];
        if (n.flags & F_PAD) == 0 && !model_zero_is_value(p, n.type_id, depth + 1) { return false; }
        field = n.next;
    }
    return true;
}

recursive fn model_resizable_array_in(p: const Program&, ty: i64, depth: i64 = 0) -> i64 {
    if ty < 0 || depth > 64 { return -1; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_ARRAY {
        if t.array_kind == A_GROW || t.array_kind == A_GROWSHRINK { return ty; }
        return -1;
    }
    if t.kind == TY_STRUCT && t.tail >= 0 { return model_resizable_array_in(p, p.nodes[t.tail].type_id, depth + 1); }
    return -1;
}
