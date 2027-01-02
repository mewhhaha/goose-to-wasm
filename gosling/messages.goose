// What is told about a wrong program beyond the place and the message: names
// that were probably meant, what a call could have taken, and through which
// calls the compiler came to the text that is wrong.
import call;

// ---- names that were meant ------------------------------------------------------------
struct Nearest { wanted: i32, limit: i64, least: i64, name: const u8[:] = "" }
fn nearest_to(name: i32) -> Nearest { let limit = max(name_text(name).len / 3, 1); return Nearest { wanted: name, limit: limit, least: limit + 1 }; }
// How many letters are to be changed, added, left out or turned around.
fn distance(a: const u8[:], b: const u8[:], limit: i64) -> i64 {
    if a.len > b.len + limit || b.len > a.len + limit || a.len > 60 || b.len > 60 { return limit + 1; }
    var older: i64[62] = [0; 62]; var old: i64[62] = [0; 62]; for k in 0..b.len + 1 { old[k] = k; }
    for i in 0..a.len {
        var row: i64[62] = [0; 62]; row[0] = i + 1;
        for k in 0..b.len {
            var one = min(min(row[k], old[k + 1]) + 1, old[k] + (if a[i] == b[k] { 0 } else { 1 })); if i > 0 && k > 0 && a[i] == b[k - 1] && a[i - 1] == b[k] { one = min(one, older[k - 1] + 1); }
            row[k + 1] = one;
        }
        older = old; old = row;
    }
    return old[b.len];
}
// A name of another file is only meant where one was written. Without `ours`, the text starts with its namespace.
fn consider(best: Nearest&, name: i32) {
    if name < 0 || name == best.wanted { return; } var s = name_text(name); if s.len == 0 || !is_word(s[0]) { return; } let wanted = name_text(best.wanted);
    if here >= 0 { let space = name_text(here); if s.len > space.len + 2 && same(s[..space.len], space) && s[space.len] == ':' { s = s[space.len + 2..]; } }
    var far = false; for c in s { if c == ':' { far = true; } } for c in wanted { if c == ':' { far = false; } } if far { return; }
    let d = distance(wanted, s, best.limit); if d < best.least { best.least = d; best.name = s; }
}
fn did_you_mean(s: u8[>..]&, best: Nearest&) { if best.least <= best.limit { format(s, "; did you mean `", best.name, "`?"); } }
fn consider_variables(best: Nearest&) { var i = vars.len - 1; while i >= 0 { if vars[i].val.kind != V_TYPE && find_var(vars[i].name) == i { consider(best, vars[i].name); } i--; } for g in globals { if g.kind <= G_CONST { consider(best, g.name); } } }
fn consider_functions(best: Nearest&) { for f in fns { if f.closure < 0 { consider(best, f.name); } } }
fn consider_types(best: Nearest&) { for v in vars { if v.val.kind == V_TYPE { consider(best, v.name); } } for g in globals { if g.kind >= G_STRUCT && g.kind <= G_ALIAS { consider(best, g.name); } } }
fn unknown_name(node: i64, name: i32) { var s = str("unknown name `", name_text(name), "`"); var best = nearest_to(name); consider_variables(best); consider_functions(best); did_you_mean(s, best); node_error(node, s); is_unknown(node); }
fn unknown_type(node: i64, name: i32) { var s = str("unknown type: ", name_text(name)); var best = nearest_to(name); consider_types(best); did_you_mean(s, best); node_error(node, s); is_unknown(node); }
fn owner_text(t: i32, s: u8[>..]&) { s.push('`'); type_text(if types[t].class == C_REF { types[t].a } else { t }, s); s.push('`'); }
fn no_field(node: i64, t: i32, name: i32, what: const u8[:]) {
    var s = str(what, ": "); owner_text(t, s); format(s, " has no field `", name_text(name), "`"); var best = nearest_to(name); let c = types[t];
    for f in c.fields..c.fields + c.field_count { consider(best, fields[f].name); } did_you_mean(s, best); node_error(node, s);
}
fn no_variant(node: i64, t: i32, name: i32, what: const u8[:] = "unknown enum variant") {
    if types[t].class != C_ENUM { node_error(node, "no such variant:", name); return; }
    var s = str(what, ": "); owner_text(t, s); format(s, " has no variant `", name_text(name), "`"); var best = nearest_to(name); let c = types[t];
    for v in c.fields..c.fields + c.field_count { consider(best, variants[v].name); } did_you_mean(s, best);
    if best.least > best.limit { var list = str("available variants:"); for v in c.fields..c.fields + c.field_count { if v - c.fields == 12 { list.append(" ..."); break; } format(list, if v == c.fields { " `" } else { ", `" }, name_text(variants[v].name), "`"); } also(SAY_NOTE, list); }
    node_error(node, s);
}

// ---- types that don't fit -------------------------------------------------------------
fn quoted_type(s: u8[>..]&, t: i32) { s.push('`'); if t < 0 { s.append("a function"); } else { type_text(t, s); } s.push('`'); }
fn is_number(t: i32) -> bool { return is_plain(t) && t != TY_BOOL && t != TY_VOID; }
// What is unknown has no right type either, which was told already.
fn after_unknown(node: i64) -> bool { if errors == 0 || unknown_at < 0 || nodes[node].at < unknown_start { return false; } for c in text[unknown_start..max(nodes[node].at as i64, unknown_start)] { if c == '\n' { return false; } } errors++; return true; }
var unknown_at: i64 = -1; var unknown_start: i64 = 0;
fn is_unknown(node: i64) { if (!dead || even_dead) && needed < 0 && !together { unknown_at = nodes[node].at; unknown_start = unknown_at; while unknown_start > 0 && text[unknown_start - 1] != '\n' { unknown_start--; } } }
fn mismatch(node: i64, from: i32, to: i32) {
    if after_unknown(node) { return; }
    var s = str("value cannot implicitly convert to the required type: got "); quoted_type(s, from); s.append(", expected "); quoted_type(s, to);
    if is_number(from) && is_number(to) { var h = str("convert explicitly with `as "); type_text(to, h); h.append("` (or `as! "); type_text(to, h); h.append("` for wrapping/bit cast)"); also(SAY_HELP, h); }
    node_error(node, s);
}
fn not_an_array(node: i64, t: i32) { if after_unknown(node) { return; } var s = str("index or slice requires an array or slice: got "); quoted_type(s, t); node_error(node, s); }
fn operands_differ(node: i64, a: i32, b: i32) { if after_unknown(node) { return; } var s = str("operator does not accept these operand types: "); quoted_type(s, a); s.append(" and "); quoted_type(s, b); node_error(node, s); }
fn call_text(s: u8[>..]&, name: i32, first: i64) { format(s, "`", name_text(name), "("); for i in first..open_vals.len { if i > first { s.append(", "); } if is_code(open_vals[i]) { s.append("a function"); } else { type_text(open_vals[i].type_id, s); } } s.append(")`"); }
fn written_text(s: u8[>..]&, node: i64) { let from: i64 = nodes[node].at; var at = from; var depth = 0; while at < from + 120 && text[at] >= 32 && !(depth == 0 && (text[at] == ',' || text[at] == ')' || text[at] == '{' || text[at] == '=' || text[at] == ';')) { let c = text[at]; if c == '(' || c == '<' || c == '[' { depth++; } if c == ')' || c == '>' && text[at - 1] != '.' || c == ']' { depth--; } s.push(c); at++; } while s.len > 0 && s[s.len - 1] == ' ' { s.pop(); } }
// What each function of the name takes, and why it isn't that.
fn no_match(node: i64, name: i32, first: i64) {
    var s = str("no overload matches this call's argument types and count: "); call_text(s, name, first); let count = open_vals.len - first;
    var f = find_functions(name); var shown = 0; while f >= 0 && shown < 6 {
        var c = str("candidate `fn ", name_text(fns[f].name)); var g: i64 = fns[f].generics; if g >= 0 { while g >= 0 { format(c, if g == fns[f].generics as i64 { "<" } else { ", " }, name_text(nodes[g].name)); g = nodes[g].next; } c.push('>'); } c.push('(');
        var p: i64 = fns[f].params; while p >= 0 { if p != fns[f].params as i64 { c.append(", "); } c.append(name_text(nodes[p].name)); if nodes[p].a >= 0 { c.append(": "); written_text(c, nodes[p].a); } p = nodes[p].next; } c.push(')');
        if fns[f].results >= 0 { c.append(" -> "); written_text(c, fns[f].results); } c.push('`');
        var why: u8[>..] = [];
        if count > fns[f].param_count || count < fns[f].required { format(why, "expects ", fns[f].required); if fns[f].required != fns[f].param_count { format(why, " to ", fns[f].param_count); } format(why, " args, got ", count); }
        else if fns[f].generics < 0 { let x = instance_for(f, first, -1); if x >= 0 { for i in 0..count { let t = type_lists[instances[x].params + 1 + i]; if t >= 0 && why.len == 0 && fitness(open_vals[first + i], t) < 0 { format(why, "argument ", i + 1, " `", name_text(nodes[param_node(f, i)].name), "`: got "); quoted_type(why, open_vals[first + i].type_id); why.append(", expected "); quoted_type(why, t); } } } }
        also(SAY_NOTE, c, function_place(f), why); shown++; f = fns[f].next;
    }
    node_error(node, s);
}
fn no_function(node: i64, name: i32, first: i64) {
    var s = str("no overload matches this call's argument types and count: "); call_text(s, name, first);
    var n = str("no function named `", name_text(name), "` is in scope"); var best = nearest_to(name); consider_functions(best); did_you_mean(n, best); also(SAY_NOTE, n); node_error(node, s);
}

// ---- where a name was declared --------------------------------------------------------
fn is_name_at(at: i64, name: const u8[:]) -> bool { return at + name.len < text.len && same(text[at..at + name.len], name) && !is_word(text[at + name.len]) && (at == 0 || !is_word(text[at - 1])); }
// The name of a declaration that starts at a place.
fn name_place(at: i64, name: i32) -> i64 { var s = name_text(name); var from = s.len; while from > 0 && s[from - 1] != ':' { from--; } s = s[from..]; for k in at..at + 300 { if k >= text.len { break; } if is_name_at(k, s) { return k; } } return at; }
fn function_place(f: i64) -> i64 {
    var s = name_text(fns[f].name); var from = s.len; while from > 0 && s[from - 1] != ':' { from--; } s = s[from..]; var at: i64 = if fns[f].params >= 0 { nodes[fns[f].params].at } else { fns[f].body_at };
    for k in 0..400 { if at - k < 3 { break; } if text[at - k - 1] == ' ' && is_name_at(at - k, s) { return at - k; } } return at;
}
// The last `let` or `var` before a place that declares the name, or the parameter.
fn declared_near(at: i64, f: i64, name: i32) -> i64 {
    if f >= 0 { var p: i64 = fns[f].params; while p >= 0 { if nodes[p].name == name { return nodes[p].at; } p = nodes[p].next; } }
    let s = name_text(name); let start = sources[source_of(at)].start; var k = at - 1;
    while k > start && !(text[k] == '\n' && text[k + 1] == '}') { if is_name_at(k, s) { var b = k - 1; while b > start && text[b] == ' ' { b--; } if b > start + 1 && (is_name_at(b - 2, "let") || is_name_at(b - 2, "var")) { return k; } if text[b] == ',' || is_name_at(b - 2, "for") || text[b] == '{' { var w = b; while w > start && (is_word(text[w]) || text[w] == ' ' || text[w] == ',') { w--; } for c in w..b { if is_name_at(c, "let") || is_name_at(c, "var") || is_name_at(c, "for") { return k; } } } } k--; }
    return -1;
}
fn set_again(node: i64, name: i32, f: i64) {
    let at = declared_near(nodes[node].at, f, name); if at >= 0 { also(SAY_NOTE, str("`", name_text(name), "` declared"), at); } also(SAY_HELP, str("declare `", name_text(name), "` with `var` to allow reassignment"));
    node_error(node, "let binding cannot be assigned again:", name);
}

// ---- the calls that led there ---------------------------------------------------------
// Of each function that is made: which one asked for it first, and where. Only
// while one process works, which is the one that tells.
struct AskedBy { maker: i32, at: i32 }
var asked_by: AskedBy[>..] = [];
fn note_asked(x: i32) { if together { return; } while asked_by.len <= x { asked_by.push(AskedBy { -1, -1 }); } if asked_by[x].at < 0 { asked_by[x] = AskedBy { maker, noted }; } }
// The name without the file or namespace in front.
fn own_text(name: i32) -> const u8[:] { let all_of = name_text(name); var i = all_of.len; while i > 0 && all_of[i - 1] != ':' { i--; } return all_of[i..]; }
fn add_stack() {
    var k: i64 = frame; var count = 0; if frames.len == 0 { return; }
    while k > 0 && k < frames.len && count < 6 { let f: i64 = frames[k].f; if frames[k].at >= 0 && fns[f].name >= W_MAIN && (fns[f].generics >= 0 || (fns[f].flags & FN_LIBRARY) != 0 || is_open(fns[f].params)) { also(SAY_NOTE, str("while instantiating `", own_text(fns[f].name), "` called from"), name_near(frames[k].at)); count++; } k--; while k > 0 && frames[k].at == frames[k + 1].at { k--; } }
    var x = maker; while x >= 0 && x < asked_by.len && count < 6 {
        let f: i64 = instances[x].f; let one = asked_by[x]; if one.at < 0 || one.maker < 0 || one.maker == x || fns[f].generics < 0 && (fns[f].flags & FN_LIBRARY) == 0 { return; }
        also(SAY_NOTE, str("while instantiating `", own_text(fns[f].name), "` called from"), name_near(one.at)); count++; x = one.maker;
    }
}

// ---- what is missing ------------------------------------------------------------------
fn no_value_for(node: i64, t: i32) {
    var s = str("record literal leaves a field without an initializer: "); owner_text(t, s); s.append(" is missing"); var count = 0; let c = types[t];
    for f in c.fields..c.fields + c.field_count { if fields[f].init < 0 && binding_of(node, f, f - c.fields) < 0 && !may_be_left_out(node, f) && types[fields[f].type_id].class != C_GROW { format(s, if count == 0 { " `" } else { ", `" }, name_text(fields[f].name), "`"); count++; } }
    also(SAY_HELP, "provide initializers for the missing field(s) or add default values"); node_error(node, s);
}
fn left_out(m: Matching&) {
    var s = str("match does not cover every possible value: missing variant(s):"); var count = 0; let t = types[m.v.type_id];
    for v in t.fields..t.fields + t.field_count { var has = !is_listed(m.listed, variants[v].name); for s in seen_tags[m.seen..] { if s == variants[v].tag { has = true; } } if !has { format(s, if count == 0 { " `" } else { ", `" }, name_text(variants[v].name), "`"); count++; } }
    also(SAY_HELP, "add the missing arm(s) or a wildcard `_ => ...`"); node_error(m.node, s);
}

// ---- for what life.goose tells --------------------------------------------------------
// What variables hold, by the number of the entry that made it, or for those with slots -1 less the slot's number.
struct VarName { maker: i32, entry: i32, name: i32 }
var var_names: VarName[>..] = [];
// Copies of a function's text in another one, and their part of the trace.
struct Copy { maker: i32, f: i32, at: i32, first: i32, last: i32 }
var copies: Copy[>..] = [];
fn note_variable(name: i32, v: Val) {
    if errors > 0 { return; }
    if v.kind == V_MEMORY || v.kind == V_VALUE { if v.from > 0 { var_names.push(VarName { maker, v.from, name }); } return; }
    if v.kind == V_SLOTS { for i in leaf_count(v.type_id) { var_names.push(VarName { maker, -1 - v.a - i as i32, name }); } }
    else if v.kind == V_LEAVES { for i in leaf_count(v.type_id) { if parts[v.a + i].from > 0 { var_names.push(VarName { maker, parts[v.a + i].from, name }); } } }
}
