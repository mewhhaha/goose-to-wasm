// Tokens on demand. The parser asks for one token at a time, so a function
// body is read when the function is compiled, and nothing keeps a token table.
import std;
import os;

// Punctuation. An operator's value is also what the syntax tree stores.
let T_EOF: u8 = 0;
let T_NAME: u8 = 1;
let T_INT: u8 = 2;
let T_FLOAT: u8 = 3;
let T_STRING: u8 = 4;
let T_LPAREN: u8 = 5;
let T_RPAREN: u8 = 6;
let T_LBRACK: u8 = 7;
let T_RBRACK: u8 = 8;
let T_LCURLY: u8 = 9;
let T_RCURLY: u8 = 10;
let T_COMMA: u8 = 11;
let T_SEMI: u8 = 12;
let T_COLON: u8 = 13;
let T_QUESTION: u8 = 14;
let T_SCOPE: u8 = 15;      // ::
let T_DOT: u8 = 16;
let T_DOTDOT: u8 = 17;
let T_BIND: u8 = 18;       // .=
let T_ARROW: u8 = 19;
let T_FATARROW: u8 = 20;
let T_NOT: u8 = 21;
let T_INV: u8 = 22;
let T_INC: u8 = 23;
let T_DEC: u8 = 24;
let T_ANDAND: u8 = 25;
let T_OROR: u8 = 26;
let T_SAME: u8 = 27;       // .==
let T_NSAME: u8 = 28;      // .!=
// Comparisons, then arithmetic. `op=` is the operator plus T_SET.
let T_EQ: u8 = 32;
let T_NE: u8 = 33;
let T_LT: u8 = 34;
let T_GT: u8 = 35;
let T_LE: u8 = 36;
let T_GE: u8 = 37;
let T_ADD: u8 = 40;
let T_SUB: u8 = 41;
let T_MUL: u8 = 42;
let T_DIV: u8 = 43;
let T_MOD: u8 = 44;
let T_AND: u8 = 45;
let T_OR: u8 = 46;
let T_XOR: u8 = 47;
let T_SHL: u8 = 48;
let T_SHR: u8 = 49;
let T_ASSIGN: u8 = 64;
let T_SET: u8 = 64;

// Words come after the punctuation, in the order of KEYWORDS. The names of
// the first ones are interned first, so a name's number says what it is.
let KW: u8 = 128;
let KEYWORDS: const u8[:] =
    "import namespace struct enum type fn thread_fn export simd recursive let var extern const pad reusable if else while for in loop block guard match return break continue as true false null self defer bool varint i8 i16 i32 i64 u8 u16 u32 u64 f32 f64 ";
let K_IMPORT: u8 = 128;
let K_NAMESPACE: u8 = 129;
let K_STRUCT: u8 = 130;
let K_ENUM: u8 = 131;
let K_TYPE: u8 = 132;
let K_FN: u8 = 133;
let K_THREADFN: u8 = 134;
let K_EXPORT: u8 = 135;
let K_SIMD: u8 = 136;
let K_RECURSIVE: u8 = 137;
let K_LET: u8 = 138;
let K_VAR: u8 = 139;
let K_EXTERN: u8 = 140;
let K_CONST: u8 = 141;
let K_PAD: u8 = 142;
let K_REUSABLE: u8 = 143;
let K_IF: u8 = 144;
let K_ELSE: u8 = 145;
let K_WHILE: u8 = 146;
let K_FOR: u8 = 147;
let K_IN: u8 = 148;
let K_LOOP: u8 = 149;
let K_BLOCK: u8 = 150;
let K_GUARD: u8 = 151;
let K_MATCH: u8 = 152;
let K_RETURN: u8 = 153;
let K_BREAK: u8 = 154;
let K_CONTINUE: u8 = 155;
let K_AS: u8 = 156;
let K_TRUE: u8 = 157;
let K_FALSE: u8 = 158;
let K_NULL: u8 = 159;
let K_SELF: u8 = 160;
let K_DEFER: u8 = 161;
let K_BOOL: u8 = 162;
let K_F64: u8 = 173;
let KEYWORD_COUNT: i64 = 46;

// Names used by the language itself, interned after the keywords.
let WORDS: const u8[:] =
    "inline checkfree root from it _ len cap trusted deprecated linear main upto coro print str format assert abort exit push append pop pop_n resize clear copy default bytes_of from_bytes to_bytes index_of hardware_threads embed_file src_line src_file fields variants types has_default same holds_linear move_from trim_memory alloc_index alloc_ref alloc_slice free free_slice realloc_slice check_length range_index take replace thread_spawn thread_spawn_contained thread_wait qput qget qpoll qlimit embed_shader yield resume result ";
let W_INLINE: i64 = 46;
let W_CHECKFREE: i64 = 47;
let W_ROOT: i64 = 48;
let W_FROM: i64 = 49;
let W_IT: i64 = 50;
let W_UNDERSCORE: i64 = 51;
let W_LEN: i64 = 52;
let W_CAP: i64 = 53;
let W_TRUSTED: i64 = 54;
let W_DEPRECATED: i64 = 55;
let W_LINEAR: i64 = 56;
let W_MAIN: i64 = 57;
let W_UPTO: i64 = 58;
let W_CORO: i64 = 59;
let W_PRINT: i64 = 60;
let W_STR: i64 = 61;
let W_FORMAT: i64 = 62;
let W_ASSERT: i64 = 63;
let W_ABORT: i64 = 64;
let W_EXIT: i64 = 65;
let W_PUSH: i64 = 66;
let W_APPEND: i64 = 67;
let W_POP: i64 = 68;
let W_POP_N: i64 = 69;
let W_RESIZE: i64 = 70;
let W_CLEAR: i64 = 71;
let W_COPY: i64 = 72;
let W_DEFAULT: i64 = 73;
let W_BYTES_OF: i64 = 74;
let W_FROM_BYTES: i64 = 75;
let W_TO_BYTES: i64 = 76;
let W_INDEX_OF: i64 = 77;
let W_HARDWARE_THREADS: i64 = 78;
let W_EMBED_FILE: i64 = 79;
let W_SRC_LINE: i64 = 80;
let W_SRC_FILE: i64 = 81;
let W_FIELDS: i64 = 82;
let W_HAS_DEFAULT: i64 = 85;
let W_SAME: i64 = 86;
let W_HOLDS_LINEAR: i64 = 87;
let W_MOVE_FROM: i64 = 88;
let W_TRIM_MEMORY: i64 = 89;
let W_ALLOC_INDEX: i64 = 90;
let W_ALLOC_REF: i64 = 91;
let W_ALLOC_SLICE: i64 = 92;
let W_FREE: i64 = 93;
let W_FREE_SLICE: i64 = 94;
let W_REALLOC_SLICE: i64 = 95;
let W_CHECK_LENGTH: i64 = 96;
let W_RANGE_INDEX: i64 = 97;
let W_TAKE: i64 = 98;
let W_REPLACE: i64 = 99;
let W_SPAWN: i64 = 100;
let W_WAIT: i64 = 102;
let W_QPUT: i64 = 103;
let W_QGET: i64 = 104;
let W_QLIMIT: i64 = 106;
let W_LAST_BUILTIN: i64 = 106;
let W_EMBED_SHADER: i64 = 107;
let W_YIELD: i64 = 108;
let W_RESUME: i64 = 109;
let W_RESULT: i64 = 110;

// Every source, one after another, each with a zero byte behind it.
var text: u8[>..] = [];
// `root`: the folder that its imports start from, in `strings`.
struct Source { path_start: i64, path_end: i64, start: i64, end: i64, library: bool, root_start: i64 = 0, root_end: i64 = 0, package: i64 = -1 }
var sources: Source[>..] = [];
// A package from a repository has an address and a version.
struct Package { name: i64, folder: i64, folder_len: i64, url: i64, url_len: i64, version: i64, version_len: i64, main_thread: bool = false }
var packages: Package[>..] = [];

// A name, the first function that has it, and the variable, constant or type
// that has it.
struct Name { start: i32, len: i32, hash: u32, next: i32, fns: i32 = -1, global: i32 = -1, plain: i32 = -1, type_too: i32 = -1, alias: bool = false }   // plain: this is `::plain`
var names: Name[>..] = [];
var name_heads: i32[>..] = [];
let NAME_BUCKETS: i64 = 65536;

// Strings with their escapes resolved.
var strings: u8[>..] = [];

struct Token { kind: u8 = 0, line: i32 = 1, start: i64 = 0, end: i64 = 0, value: i64 = 0, len: i64 = 0 }
var tok: Token = Token {};
var lex_at: i64 = 0;
var lex_line: i32 = 1;
var errors: i64 = 0;

fn source_of(at: i64) -> i64 {
    var low = 0; var high = sources.len - 1;
    while low < high { let mid = (low + high + 1) / 2; if sources[mid].start <= at { low = mid; } else { high = mid - 1; } }
    return low;
}
// ---- messages --------------------------------------------------------------
// The program is shown where the message is about it, with a mark under that word.
var as_json: bool = false; var in_color: bool = false; var quiet: bool = false;      // no errors
 var shown: i64 = 0;
// How many bytes the character at a place has, or 0 if that isn't UTF-8.
fn character(s: const u8[:], i: i64) -> i64 {
    let c = s[i]; let size = if c < 128 { 1 } else if c >= 0xc2 && c < 0xe0 { 2 } else if c >= 0xe0 && c < 0xf0 { 3 } else if c >= 0xf0 && c < 0xf5 { 4 } else { 0 };
    if size < 2 { return size; } if i + size > s.len { return 0; } for k in 1..size { if (s[i + k] & 0xc0) != 0x80 { return 0; } }
    let d = s[i + 1]; return if c == 0xe0 && d < 0xa0 || c == 0xed && d > 0x9f || c == 0xf0 && d < 0x90 || c == 0xf4 && d > 0x8f { 0 } else { size };
}
fn json(out: u8[>..]&, s: const u8[:]) {
    out.push('"'); var i = 0;
    while i < s.len {
        let c = s[i]; let size = character(s, i); if c == '"' || c == '\\' { out.push('\\'); }
        if c < 32 || size == 0 { out.append("\\u00"); out.push("0123456789abcdef"[c >> 4]); out.push("0123456789abcdef"[c & 15]); i++; } else { out.append(s[i..i + size]); i += size; }
    }
    out.push('"');
}
fn is_word(c: u8) -> bool { return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || c >= 128; }
fn is_sign(c: u8) -> bool { for s in "=<>&|+-*/.!:^%" { if s == c { return true; } } return false; }
// How many columns the character at a place takes: none if it goes onto the one before, two for most of East Asia.
fn columns(i: i64) -> i64 {
    let size = character(text, i); if size == 0 { return if text[i] >= 128 && text[i] < 192 { 0 } else { 1 }; } var c: i64 = text[i]; if size > 1 { c = c & (0x7f >> size); for k in 1..size { c = c << 6 | (text[i + k] & 0x3f) as i64; } }
    let none = [0x300, 0x36f, 0x483, 0x489, 0x591, 0x5bd, 0x610, 0x61a, 0x64b, 0x65f, 0x93c, 0x93c, 0x94d, 0x94d, 0xe31, 0xe31, 0xe34, 0xe3a, 0xe47, 0xe4e, 0x1ab0, 0x1aff, 0x1dc0, 0x1dff, 0x200b, 0x200f, 0x20d0, 0x20ff, 0x302a, 0x302d, 0x3099, 0x309a, 0xfe00, 0xfe0f, 0xfe20, 0xfe2f, 0xe0100, 0xe01ef];
    let two = [0x1100, 0x115f, 0x2e80, 0x303e, 0x3041, 0x33ff, 0x3400, 0x4dbf, 0x4e00, 0xa4cf, 0xa960, 0xa97f, 0xac00, 0xd7a3, 0xf900, 0xfaff, 0xfe30, 0xfe6f, 0xff00, 0xff60, 0xffe0, 0xffe6, 0x1f300, 0x1f64f, 0x1f680, 0x1f6ff, 0x1f900, 0x1f9ff, 0x20000, 0x3fffd];
    for k in 0..none.len / 2 { if c >= none[2 * k] && c <= none[2 * k + 1] { return 0; } } for k in 0..two.len / 2 { if c >= two[2 * k] && c <= two[2 * k + 1] { return 2; } } return 1;
}
// The end of the word, text or sign at a place.
fn word_end(at: i64) -> i64 {
    var end = at + 1; let c = text[at];
    if is_word(c) { while is_word(text[end]) { end++; } } else if c == '"' || c == '\'' { while text[end] >= 32 && text[end] != c { end += if text[end] == '\\' && text[end + 1] >= 32 { 2 } else { 1 }; } if text[end] == c { end++; } }
    else if is_sign(c) { while text[end] == c || text[end] == '=' || c == '-' && text[end] == '>' { end++; } }
    return end;
}
// A call is known by its bracket, and a member by its dot: this gives their names.
fn name_near(at: i64) -> i64 {
    var i = at; if text[i] == '.' && is_word(text[i + 1]) { return i + 1; } if text[i] != '(' { return at; } while i > 0 && is_word(text[i - 1]) { i--; } return i;
}
fn paint(out: u8[>..]&, color: const u8[:]) { if in_color { out.append("\x1b["); out.append(color); out.push('m'); } }
// The line of the last place asked for, as most are asked for in their order.
var seen_at: i64 = -1; var seen_line: i64 = 0; var seen_start: i64 = 0;
fn place_text(out: u8[>..]&, at: i64) -> i64 {
    let s = sources[source_of(at)]; if seen_at < s.start || seen_at > at { seen_at = s.start; seen_line = 1; seen_start = s.start; }
    for i in seen_at..at { if text[i] == '\n' { seen_line++; seen_start = i + 1; } } seen_at = at;
    out.append(strings[s.path_start..s.path_end]); format(out, ":", seen_line, ":", at - seen_start + 1); return seen_line;
}
fn source_line(out: u8[>..]&, at: i64, line: i64) {
    let s = sources[source_of(at)]; var start = at; while start > s.start && text[start - 1] != '\n' { start--; } var stop = at; while stop < s.end && text[stop] != '\n' && text[stop] != '\r' { stop++; }
    if stop - start > 240 || stop == start || at == s.start { return; } var digits: u8[>..] = []; digits.format(line); paint(out, "1;34"); for _ in digits.len..4 { out.push(' '); } if digits.len > 3 { out.push(' '); } out.append(digits); out.append(" | "); paint(out, "0");
    var before = 0; var under = 0; let end = min(word_end(at), stop);
    for i in start..stop { let c = text[i]; let wide = if c == '\t' { out.append("    "); 4 } else { out.push(c); if c < 128 { 1 } else if c < 192 { 0 } else { columns(i) } }; if i < at { before += wide; } else if i < end { under += wide; } }
    out.push('\n'); paint(out, "1;34"); for _ in 0..max(digits.len + 1, 4) { out.push(' '); } out.append(" | "); paint(out, "0"); for _ in 0..before { out.push(' '); } paint(out, "1;31"); out.push('^'); for _ in 1..under { out.push('~'); } paint(out, "0"); out.push('\n');
}
// More about the next message, in lines below it.
let SAY_NOTE: u8 = 0; let SAY_HELP: u8 = 1; let SAY_IN: u8 = 2; let SAY_SHOWN: u8 = 3;       // the last one is a note that shows its line
struct Also { kind: u8, at: i64, start: i64, middle: i64, end: i64 }
var also_said: Also[>..] = []; var also_text: u8[>..] = [];
// The place goes after what is said, and `more` in brackets after that.
fn also(kind: u8, s: const u8[:], at: i64 = -1, more: const u8[:] = "") { let start = also_text.len; also_text.append(s); let middle = also_text.len; also_text.append(more); also_said.push(Also { kind, at, start, middle, also_text.len }); }
fn say_no_more() { also_said.clear(); also_text.clear(); }
// Says something about the program at `at`.
fn say(severity: const u8[:], color: const u8[:], place: i64, message: const u8[:]) {
    if quiet { say_no_more(); return; } var out: u8[>..] = []; let at = name_near(place);
    if as_json {
        let s = sources[source_of(at)]; var where: u8[>..] = []; let line = place_text(where, at); var start = at; while start > s.start && text[start - 1] != '\n' { start--; }
        out.append(if shown == 0 { "[{" } else { ",{" }); out.append("\"severity\":"); json(out, severity); out.append(",\"file\":"); json(out, strings[s.path_start..s.path_end]); format(out, ",\"line\":", line, ",\"column\":", at - start + 1, ",\"start\":", at - s.start, ",\"end\":", word_end(at) - s.start, ",\"message\":"); json(out, message);
        out.append(",\"notes\":["); for n, i in also_said { if i > 0 { out.push(','); } var note: u8[>..] = []; also_line(note, n); json(out, note); } out.append("]}");
    } else {
        paint(out, "1"); let line = place_text(out, at); paint(out, "0"); out.append(": "); paint(out, color); out.append(severity); out.push(':'); paint(out, "0"); out.push(' '); paint(out, "1"); out.append(message); paint(out, "0"); out.push('\n'); source_line(out, at, line);
        for n in also_said { out.append("  "); also_line(out, n); out.push('\n'); if n.kind == SAY_SHOWN { var where: u8[>..] = []; source_line(out, name_near(n.at), place_text(where, name_near(n.at))); } }
    }
    say_no_more(); shown++; told_text.append(out); if together || errors > 0 { tell_out(""); }
}
fn also_line(out: u8[>..]&, n: Also) {
    if n.kind != SAY_IN { if !as_json { paint(out, if n.kind == SAY_HELP { "1;32" } else { "1;36" }); } out.append(if n.kind == SAY_HELP { "help:" } else { "note:" }); if !as_json { paint(out, "0"); } out.push(' '); }
    out.append(also_text[n.start..n.middle]); if n.at >= 0 { if n.kind != SAY_IN { out.append(if n.middle - n.start > 4 && same(also_text[n.middle - 4..n.middle], "from") { " " } else { " at " }); } place_text(out, if n.kind == SAY_SHOWN { name_near(n.at) } else { n.at }); } if n.end > n.middle { format(out, if n.kind == SAY_IN { "" } else { " (" }, also_text[n.middle..n.end], if n.kind == SAY_IN { "" } else { ")" }); }
}
var told_text: u8[>..] = [];
// Where goosew calls, it only wants to see warnings, which then go to the other output.
var to_goosew: bool = false;
fn tell_out(s: const u8[:]) { told_text.append(s); if to_goosew { write_stdout(told_text); } else { write_stderr(told_text); } told_text.clear(); }
fn messages_end() { tell_out(if !as_json || quiet { "" } else if shown == 0 { "[]\n" } else { "]\n" }); }
// A function that is copied to several places is read several times.
var error_places: i64[>..] = [];
fn error_at(at: i64, message: const u8[:]) { if together { exit(AGAIN_ALONE); } if let_lent && !lets_move { exit(LETS_MOVE); } errors++; for p in error_places { if p == at { say_no_more(); return; } } error_places.push(at); if error_places.len <= 20 { say("error", "1;31", at, message); } say_no_more(); }
// While `tentative`, the parser only tries a reading and takes no error for good.
var tentative: bool = false;
var failed: bool = false;
fn syntax_error(message: const u8[:]) { failed = true; if tentative { say_no_more(); tok.kind = T_EOF; return; } error_at(tok.start, message); lex_at = text.len - 1; tok.kind = T_EOF; }

fn intern(s: const u8[:]) -> i64 {
    var h: u32 = 0;
    for c in s { h = (h ^ c) * 16777619; }
    return intern_hashed(s, h ^ (h >> 15));
}
fn intern_hashed(s: const u8[:], h: u32) -> i64 {
    let bucket = h & (NAME_BUCKETS - 1);
    var id = name_heads[bucket];
    while id >= 0 {
        let n: const Name& = names[id];
        if n.hash == h && n.len == s.len && same(strings[n.start as i64..n.start + n.len], s) { return id; }
        id = n.next;
    }
    let start = strings.len as i32;
    strings.append(s);
    names.push(Name { start: start, len: s.len as i32, hash: h, next: name_heads[bucket] });
    name_heads[bucket] = (names.len - 1) as i32;
    return names.len - 1;
}
fn same(a: const u8[:], b: const u8[:]) -> bool {
    if a.len != b.len { return false; }
    for c, i in a { if c != b[i] { return false; } }
    return true;
}
fn name_text(id: i64) -> const u8[:] {
    if id < 0 { return "?"; }
    let n = names[id];
    return strings[n.start as i64..n.start + n.len];
}
fn lexer_start() {
    name_heads.resize(NAME_BUCKETS, -1);
    text.push(0);
    for list in 0..2 {
        let words = if list == 0 { KEYWORDS } else { WORDS };
        var from = 0;
        for c, i in words { if c == ' ' { intern(words[from..i]); from = i + 1; } }
    }
}

// What a byte starts: 0 anything else, 1 a name, 2 a digit, 3 space.
let BYTE_CLASS: u8[128] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 0, 0, 0, 0, 0, 0,
    0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 1,
    0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0,
];
inline fn class_of(c: u8) -> i64 { if c >= 128 { return 1; } return BYTE_CLASS[c]; }
fn hex_digit(c: u8) -> i64 {
    if c >= '0' && c <= '9' { return c - '0'; }
    if c >= 'a' && c <= 'f' { return c - 'a' + 10; }
    if c >= 'A' && c <= 'F' { return c - 'A' + 10; }
    return -1;
}

fn next_token() {
    let bytes: const u8[:] = text;
    var at = lex_at;
    // Space and comments.
    loop {
        let c = bytes[at];
        if c == ' ' || c == '\t' || c == '\r' { at++; }
        else if c == '\n' { at++; lex_line++; }
        else if c == '/' && bytes[at + 1] == '/' { while bytes[at] != '\n' && bytes[at] != 0 { at++; } }
        else if c == '/' && bytes[at + 1] == '*' { at = skip_comment(at); }
        else { break; }
    }
    let c = bytes[at];
    tok.start = at; tok.line = lex_line;
    if class_of(c) == 1 {
        var h: u32 = 0; var b = c; var i = at;
        while class_of(b) == 1 || class_of(b) == 2 { h = (h ^ b) * 16777619; i++; b = bytes[i]; }
        let id = intern_hashed(bytes[at..i], h ^ (h >> 15));
        tok.kind = T_NAME; tok.value = id; tok.end = i; lex_at = i;
        if id < KEYWORD_COUNT { tok.kind = KW + (id as u8); }
        return;
    }
    if class_of(c) == 2 { lex_number(at); return; }
    if c == '"' || c == '\'' { lex_string(at, c); return; }
    let d = bytes[at + (if c == 0 { 0 } else { 1 })];
    var kind = T_EOF; var size = 1;
    if c == '(' { kind = T_LPAREN; } else if c == ')' { kind = T_RPAREN; }
    else if c == '[' { kind = T_LBRACK; } else if c == ']' { kind = T_RBRACK; }
    else if c == '{' { kind = T_LCURLY; } else if c == '}' { kind = T_RCURLY; }
    else if c == ',' { kind = T_COMMA; } else if c == ';' { kind = T_SEMI; }
    else if c == '?' { kind = T_QUESTION; } else if c == '~' { kind = T_INV; }
    else if c == ':' { kind = T_COLON; if d == ':' { kind = T_SCOPE; size = 2; } }
    else if c == '.' {
        kind = T_DOT; let e = bytes[at + 2];
        if d == '.' { kind = T_DOTDOT; size = 2; }
        else if d == '=' { kind = T_BIND; size = 2; if e == '=' { kind = T_SAME; size = 3; } }
        else if d == '!' && e == '=' { kind = T_NSAME; size = 3; }
    }
    else if c == '=' { kind = T_ASSIGN; if d == '=' { kind = T_EQ; size = 2; } else if d == '>' { kind = T_FATARROW; size = 2; } }
    else if c == '!' { kind = T_NOT; if d == '=' { kind = T_NE; size = 2; } }
    else if c == '<' {
        kind = T_LT;
        if d == '=' { kind = T_LE; size = 2; }
        else if d == '<' { kind = T_SHL; size = 2; if bytes[at + 2] == '=' { kind = T_SHL + T_SET; size = 3; } }
    }
    else if c == '>' {
        kind = T_GT;
        if d == '=' { kind = T_GE; size = 2; }
        else if d == '>' { kind = T_SHR; size = 2; if bytes[at + 2] == '=' { kind = T_SHR + T_SET; size = 3; } }
    }
    else if c == '&' && d == '&' { kind = T_ANDAND; size = 2; }
    else if c == '|' && d == '|' { kind = T_OROR; size = 2; }
    else if c == '+' && d == '+' { kind = T_INC; size = 2; }
    else if c == '-' && d == '-' { kind = T_DEC; size = 2; }
    else if c == '-' && d == '>' { kind = T_ARROW; size = 2; }
    else if c != 0 {
        kind = if c == '+' { T_ADD } else if c == '-' { T_SUB } else if c == '*' { T_MUL } else if c == '/' { T_DIV }
               else if c == '%' { T_MOD } else if c == '&' { T_AND } else if c == '|' { T_OR } else if c == '^' { T_XOR } else { T_EOF };
        if kind == T_EOF { tok.end = at + 1; syntax_error("unexpected character"); return; }
        if d == '=' { kind += T_SET; size = 2; }
    } else { size = 0; }
    tok.kind = kind; tok.end = at + size; lex_at = at + size;
}
fn skip_comment(start: i64) -> i64 {
    var depth = 1; var at = start + 2;
    while depth > 0 && text[at] != 0 {
        if text[at] == '\n' { lex_line++; }
        if text[at] == '/' && text[at + 1] == '*' { depth++; at++; }
        else if text[at] == '*' && text[at + 1] == '/' { depth--; at++; }
        at++;
    }
    if depth > 0 { tok.start = start; tok.line = lex_line; syntax_error("this comment has no end"); } return at;
}
fn lex_number(start: i64) {
    var at = start; var radix: u64 = 10; var value: u64 = 0; var float = false;
    if text[at] == '0' && (text[at + 1] == 'x' || text[at + 1] == 'X') { radix = 16; at += 2; }
    loop {
        let d = hex_digit(text[at]);
        if text[at] == '_' { let next = hex_digit(text[at + 1]); let last = hex_digit(text[at - 1]); if next < 0 || next >= radix as i64 || last < 0 { syntax_error("`_` stands between two digits of a number"); return; } }
        else { if d < 0 || d >= (radix as i64) { break; } value = value * radix + (d as u64); }
        at++;
    }
    tok.len = if value > 0x7fffffffffffffff { 1 } else { 0 };   // only a u64 holds it
    if radix == 16 {
        // 0x1.8p3: 1.5 * 8.
        var end = at; if text[end] == '.' { end++; while hex_digit(text[end]) >= 0 || text[end] == '_' { end++; } }
        if (text[end] == 'p' || text[end] == 'P') && (class_of(text[end + 1]) == 2 || (text[end + 1] == '-' || text[end + 1] == '+') && class_of(text[end + 2]) == 2) {
            var power: i64 = 0; if text[at] == '.' { at++; while at < end { if text[at] != '_' { value = value * 16 + hex_digit(text[at]) as u64; power -= 4; } at++; } }
            at++; let minus = text[at] == '-'; if minus || text[at] == '+' { at++; } var e = 0; while class_of(text[at]) == 2 { if e < 5000 { e = e * 10 + text[at] - '0'; } at++; }
            power += if minus { -e } else { e }; var v = value as f64; while power > 0 { v *= 2.0; power--; } while power < 0 { v *= 0.5; power++; }
            tok.kind = T_FLOAT; tok.value = float_text::bits_of(v) as! i64; tok.end = at; lex_at = at; return;
        }
    }
    if radix == 10 {
        if text[at] == '.' && class_of(text[at + 1]) == 2 { float = true; at++; while class_of(text[at]) == 2 || text[at] == '_' { if text[at] == '_' && (class_of(text[at + 1]) != 2 || class_of(text[at - 1]) != 2) { syntax_error("`_` stands between two digits of a number"); return; } at++; } }
        if (text[at] == 'e' || text[at] == 'E') && (class_of(text[at + 1]) == 2 || (text[at + 1] == '-' || text[at + 1] == '+') && class_of(text[at + 2]) == 2) {
            float = true; at += 2; while class_of(text[at]) == 2 { at++; }
        }
    }
    tok.kind = T_INT; tok.value = value as! i64;
    if float {
        tok.kind = T_FLOAT;
        var digits: u8[>..] = [];
        for c in text[start..at] { if c != '_' { digits.push(c); } }
        let parsed, _ = parse_flt(digits);
        tok.value = float_text::bits_of(parsed) as! i64;
    }
    tok.end = at; lex_at = at;
}
fn lex_string(start: i64, quote: u8) {
    var at = start + 1;
    tok.value = strings.len; tok.kind = T_STRING;
    if quote == '"' && text[at] == '"' && text[at + 1] == '"' { lex_raw_string(at + 2); return; }
    while text[at] != quote {
        var c = text[at];
        if c == 0 || c == '\n' { tok.end = at; syntax_error("unterminated literal"); return; }
        at++;
        if c == '\\' {
            c = text[at]; at++;
            if c == 'n' { c = '\n'; } else if c == 'r' { c = '\r'; } else if c == 't' { c = '\t'; } else if c == '0' { c = 0; }
            else if c == 'x' { if hex_digit(text[at]) < 0 || hex_digit(text[at + 1]) < 0 { syntax_error("`\\x` needs two hexadecimal digits"); return; } c = (hex_digit(text[at]) * 16 + hex_digit(text[at + 1])) as! u8; at += 2; }
            else if c != '\\' && c != '"' && c != '\'' { syntax_error("no such escape in a text"); return; }
        }
        strings.push(c);
    }
    tok.len = strings.len - tok.value; tok.end = at + 1; lex_at = at + 1;
    if quote == '\'' { tok.kind = T_INT; if tok.len == 1 { tok.value = strings[tok.value]; } tok.len = 0; }
}
// """ ... """: the lines lose the space that the closing quotes have before them.
fn lex_raw_string(start: i64) {
    var at = start;
    while text[at] != 0 && !(text[at] == '"' && text[at + 1] == '"' && text[at + 2] == '"') { at++; }
    let end = at; var indent = 0;
    while end - indent > start && (text[end - indent - 1] == ' ' || text[end - indent - 1] == '\t') { indent++; }
    let multi = text[start] == '\n' || text[start] == '\r';
    let closes = end - indent > start && text[end - indent - 1] == '\n';
    if multi && !closes { syntax_error("only space can stand before the quotes that end this text"); return; }
    if !multi { for c in text[start..end] { if c == '\n' { syntax_error("this text starts on the line behind its first quotes"); return; } } }
    at = start;
    if multi { while text[at] != '\n' { at++; } at++; }
    let stop = if multi && closes && end - indent - 1 >= at { end - indent - 1 } else { end };
    var column = 0;
    while at < stop {
        let c = text[at];
        if c == '\n' { strings.push(c); column = 0; }
        else if c == '\r' && text[at + 1] == '\n' { }
        else { if !(multi && column < indent && (c == ' ' || c == '\t')) { if multi && column < indent { syntax_error("this line of the text has less space than its last quotes"); return; } strings.push(c); } column++; }
        at++;
    }
    for c in text[start..end] { if c == '\n' { lex_line++; } }
    tok.len = strings.len - tok.value; tok.end = end + 3; lex_at = end + 3;
}

// From behind an opening brace to its closing one. Only bytes that can hide a
// brace need a look.
// What a skipped body has: `return` with a value, and `return from`.
var body_returns: bool = false;
var body_leaves: bool = false;
fn word_at(at: i64) -> i32 {
    var end = at; loop { let c = text[end]; if c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_' || c >= '0' && c <= '9' { end++; } else { break; } }
    return if text[end] != ';' && text[end] != ' ' || end == at { -1 } else { intern(text[at..end]) as i32 };
}
var leaves_to: i64[>..] = [];      // the places of the names that are returned from
fn skip_body() {
    body_returns = false; body_leaves = false; leaves_to.clear(); var breaks = false;
    let bytes: const u8[:] = text;
    var at = lex_at; var depth = 1; var line = lex_line;
    loop {
        let c = bytes[at];
        if c >= 'a' && c != '{' && c != '}' {
            if c == 'r' && bytes[at - 1] <= ' ' && same(bytes[at..at + 6], "return") && bytes[at + 6] <= ' ' {
                at += 6; var end = at; while bytes[end] == ' ' { end++; }
                if bytes[end] != ';' && bytes[end] != '}' { body_returns = true; }
                while bytes[end] >= ' ' && bytes[end] != ';' && !same(bytes[end..end + 6], " from ") {
                    let quote = bytes[end]; end++; if quote == '"' { while bytes[end] >= ' ' && bytes[end] != quote { if bytes[end] == '\\' { end++; } end++; } end++; }
                }
                if bytes[end] == ' ' { body_leaves = true; leaves_to.push(end + 6); } continue;
            }
            if c == 'b' && bytes[at + 5] == ' ' && same(bytes[at..at + 5], "break") { breaks = true; }
            at++; continue;
        }
        if c == '{' { depth++; }
        else if c == '}' { depth--; if depth == 0 { break; } }
        else if c == '\n' { line++; }
        else if c == 0 { break; }
        else if c == '/' {
            if bytes[at + 1] == '/' { while bytes[at] != '\n' && bytes[at] != 0 { at++; } continue; }
            if bytes[at + 1] == '*' { lex_line = line; at = skip_comment(at); line = lex_line; continue; }
        } else if c == '"' || c == '\'' {
            if c == '"' && bytes[at + 1] == '"' && bytes[at + 2] == '"' {
                at += 3;
                while bytes[at] != 0 && !(bytes[at] == '"' && bytes[at + 1] == '"' && bytes[at + 2] == '"') { if bytes[at] == '\n' { line++; } at++; }
                at += 3; continue;
            }
            at++;
            while bytes[at] != c && bytes[at] != '\n' && bytes[at] != 0 { if bytes[at] == '\\' { at++; } at++; }
        }
        at++;
    }
    // Or it can end in a value.
    var end = at - 1; while end > lex_at && (bytes[end] <= ' ' || bytes[end] == '}') { end--; } if if bytes[end] == ';' { breaks } else { bytes[end] != '{' && end > lex_at } { body_returns = true; }
    lex_at = at; lex_line = line; next_token();
}

// Takes `folder/..` out of a path.
fn normal_path(path: u8[>..]&) {
    var i = 0;
    while i + 2 < path.len {
        if path[i] == '/' && path[i + 1] == '.' && path[i + 2] == '/' { for k in i..path.len - 2 { path[k] = path[k + 2]; } path.resize(path.len - 2); continue; }
        if i + 3 < path.len && path[i] == '/' && path[i + 1] == '.' && path[i + 2] == '.' && path[i + 3] == '/' && i > 0 {
            var from = i - 1; while from > 0 && path[from] != '/' { from--; }
            let whole = path[from] != '/'; if path[if whole { from } else { from + 1 }] == '.' { i++; continue; }
            let cut = (if whole { i + 4 } else { i + 3 }) - from; for k in from..path.len - cut { path[k] = path[k + cut]; } path.resize(path.len - cut); i = from;
        } else { i++; }
    }
}
