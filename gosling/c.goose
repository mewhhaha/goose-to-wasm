// From instructions to C, for a C compiler to make a native program of. What is worked out
// in place is planned as for Wasm. An address is one of the system.
import link;

// What the instructions from 0x45 on are in C: # is the first operand, @ the second.
let IN_C: const u8[:][128] = [
    "(!#)", "(#==@)", "(#!=@)", "((i32)#<(i32)@)", "(#<(u32)@)", "((i32)#>(i32)@)", "(#>(u32)@)", "((i32)#<=(i32)@)", "(#<=(u32)@)", "((i32)#>=(i32)@)", "(#>=(u32)@)",
    "(!#)", "(#==@)", "(#!=@)", "((i64)#<(i64)@)", "(#<@)", "((i64)#>(i64)@)", "(#>@)", "((i64)#<=(i64)@)", "(#<=@)", "((i64)#>=(i64)@)", "(#>=@)",
    "(#==@)", "(#!=@)", "(#<@)", "(#>@)", "(#<=@)", "(#>=@)", "(#==@)", "(#!=@)", "(#<@)", "(#>@)", "(#<=@)", "(#>=@)",
    "g_clz32(#)", "g_ctz32(#)", "(u32)__builtin_popcount(#)", "((u32)#+@)", "((u32)#-@)", "((u32)#*@)", "g_div32(#,@)", "((u32)#/@)", "g_rem32(#,@)", "((u32)#%@)", "((u32)#&@)", "((u32)#|@)", "((u32)#^@)",
    "((u32)#<<(@&31))", "(u32)((i32)#>>(@&31))", "((u32)#>>(@&31))", "g_rotl32(#,@)", "g_rotl32(#,0u-@)",
    "g_clz64(#)", "g_ctz64(#)", "(u64)__builtin_popcountll(#)", "(#+@)", "(#-@)", "(#*@)", "g_div64(#,@)", "(#/@)", "g_rem64(#,@)", "(#%@)", "(#&@)", "(#|@)", "(#^@)",
    "(#<<(@&63))", "(u64)((i64)#>>(@&63))", "(#>>(@&63))", "g_rotl64(#,@)", "g_rotl64(#,0ull-@)",
    "fabsf(#)", "(-#)", "ceilf(#)", "floorf(#)", "truncf(#)", "rintf(#)", "sqrtf(#)", "(#+@)", "(#-@)", "(#*@)", "(#/@)", "g_minf(#,@)", "g_maxf(#,@)", "copysignf(#,@)",
    "fabs(#)", "(-#)", "ceil(#)", "floor(#)", "trunc(#)", "rint(#)", "sqrt(#)", "(#+@)", "(#-@)", "(#*@)", "(#/@)", "g_min(#,@)", "g_max(#,@)", "copysign(#,@)",
    "(u32)#", "(u32)(i32)#", "(u32)#", "(u32)(i32)#", "(u32)#", "(u64)(i64)(i32)#", "(u64)(u32)#", "(u64)(i64)#", "(u64)#", "(u64)(i64)#", "(u64)#",
    "(f32)(i32)#", "(f32)(u32)#", "(f32)(i64)#", "(f32)#", "(f32)#", "(f64)(i32)#", "(f64)(u32)#", "(f64)(i64)#", "(f64)#", "(f64)#",
    "g_bits32(#)", "g_bits64(#)", "g_float32(#)", "g_float64(#)", "(u32)(i32)(i8)#", "(u32)(i32)(i16)#", "(u64)(i64)(i8)#", "(u64)(i64)(i16)#", "(u64)(i64)(i32)#",
];
fn c_type(k: u8) -> const u8[:] { return if k == W32 { "u32" } else if k == W64 { "u64" } else if k == WF32 { "f32" } else { "f64" }; }
fn c_letter(k: u8) -> u8 { return if k == W32 { 'w' } else if k == W64 { 'l' } else if k == WF32 { 's' } else { 'd' }; }
fn c_hole(target: i32, far: i64 = -1) { code_holes.push(Hole { code.len as i32, target, far }); }
fn c_local(l: i32) { format(code, "v", l); }
fn c_number(v: i64) { if v < 0 { format(code, v as! u64, "ull"); } else { format(code, v, "ull"); } }
fn c_constant(o: const Op&) {
    if o.code == O_I32 { format(code, o.imm & 0xffffffff, "u"); }
    else if o.code == O_I64 { if is_place(o.imm) { c_hole(0, o.imm); } else { c_number(o.imm); } }
    else if o.code == O_F64 && o.kind == W64 { c_hole(0, o.imm); }
    else if o.code == O_F64 { code.append("g_float64("); c_number(o.imm); code.append(")"); }
    else { format(code, "g_float32(", f32_bits(o.imm), "u)"); }
}
recursive fn c_operand(id: i32) {
    let o: const Op& = ops[id]; let c = o.code;
    if c >= O_I32 && c <= O_F64 { c_constant(o); return; } if c == O_GET && !uses[id].stays { c_local(slot_local(o.imm)); return; }
    if uses[id].home == -2 { c_value(id); return; } if c == O_PARAM { c_local(o.imm as! i32); return; }
    if c == O_FRAME { c_local(frame_local); return; } if c == O_STACKS { c_local(stacks_local); return; } c_local(uses[id].local);
}
// Something counted times a size, so the rest of the address is where the array is.
fn is_scaled(id: i32) -> bool { let c = ops[id].code; return c == L_SHL || c == L_MUL; }
// What a load or store takes as its address. Nothing else may become a pointer: C knows
// that one never goes past the ends of something, and numbers do.
var addresses: bool[>..] = [];
fn find_addresses() {
    addresses.clear(); addresses.resize(ops.len, false);
    for o in ops { if (is_load(o.code) || o.code >= O_STORE && o.code <= 0x3e) && (o.imm == 0 || !is_place(o.imm)) { addresses[o.a] = true; } }
}
// An address that stays in a local is a pointer there too, in the local of C with its number.
fn is_pointer(id: i32) -> bool { let o: const Op& = ops[id]; return addresses[id] && o.code == L_ADD && uses[id].home == -1 && is_scaled(o.a) != is_scaled(o.b); }
var pointers: i32[>..] = [];
// Clang finds neighbours, and with them vector instructions, only where it sees what
// belongs to a pointer.
recursive fn c_address(id: i32, offset: i64) {
    let placed = offset != 0 && is_place(offset);
    if placed { code.append("(G_P("); c_hole(1, offset); code.append(")+(i64)"); c_operand(id); code.push(')'); return; }
    if offset != 0 { code.append("(G_P("); c_base(id); code.append(")+"); c_number(offset); code.push(')'); return; }
    c_base(id);
}
recursive fn c_sum(o: Op) { code.append("(G_P("); c_operand(if is_scaled(o.a) { o.b } else { o.a }); code.append(")+(i64)"); c_operand(if is_scaled(o.a) { o.a } else { o.b }); code.push(')'); }
fn mark_pointer(l: i32) { for p in pointers { if p == l { return; } } pointers.push(l); }
// The address without what is added to it, where that is worked out in place.
recursive fn c_base(id: i32) {
    if is_pointer(id) { format(code, "P", uses[id].local); return; }
    let o = ops[id]; if o.code != L_ADD || uses[id].home != -2 || is_scaled(o.a) == is_scaled(o.b) { c_operand(id); return; }
    c_sum(o);
}
recursive fn c_arguments(first: i64, count: i64) { code.push('('); for k in 0..count { if k > 0 { code.push(','); } c_operand(op_args[first + k]); } code.push(')'); }
// A value in C, without a call in it: C doesn't say what it works out first.
recursive fn c_value(id: i32) {
    let o: const Op& = ops[id]; let c = o.code;
    if c >= O_NUMERIC && c <= 0xc4 { for b in IN_C[c - O_NUMERIC] { if b == '#' { c_operand(o.a); } else if b == '@' { c_operand(o.b); } else { code.push(b); } } return; }
    if is_load(c) { format(code, "L", c, "("); c_address(o.a, o.imm); code.push(')'); return; }
    if c == O_CALL && o.imm == H_SITE { code.append("g_site"); if o.b > 0 { code.push('='); c_operand(op_args[o.a]); } return; }
    if c == O_CALL { c_hole(o.imm as! i32, -2 - held_by(id)); c_arguments(o.a, o.b); return; }
    if c == O_SELECT { code.push('('); c_operand(o.c); code.push('?'); c_operand(o.a); code.push(':'); c_operand(o.b); code.push(')'); return; }
    if c == O_TRUNCATE { format(code, "g_trunc", o.imm, "("); c_operand(o.a); code.push(')'); return; }
    if c == O_GET { c_local(slot_local(o.imm)); return; }
}
fn c_keep(id: i32) {
    let h = uses[id].home; var l: i32 = 0;
    if h >= 0 { l = slot_local(h); } else { if uses[id].last <= id { return; } l = new_local(ops[id].kind); release_at(uses[id].last, l); }
    uses[id].local = l; c_local(l); code.push('=');
}
// Several results are a struct, whose name says what it has.
fn c_results(out: u8[>..]&, kinds: const u8[:]) { if kinds.len == 0 { out.append("void"); } else if kinds.len == 1 { out.append(c_type(kinds[0])); } else { out.append("R_"); for k in kinds { out.push(c_letter(k)); } } }
fn c_stacks(strides: i64) { code.append("g_top="); c_local(stacks_local); if strides > 0 { code.push('+'); c_hole(0, strides << 33 | 1); } code.push(';'); }
fn c_call(at: i32) {
    let o = ops[at];
    if o.c <= 1 { if o.c == 1 && uses[at].count > 1 { c_keep(at); } c_value(at); code.push(';'); return; }
    var kinds: u8[>..] = []; for k in 1..o.c + 1 { kinds.push(ops[at + k].kind); }
    code.append("{"); c_results(code, kinds); code.append(" r="); c_value(at); code.push(';');
    for k in 1..o.c + 1 { let id = at + k; if id < ops.len && ops[id].code == O_RESULT && ops[id].a == at && uses[id].count > 0 { let from = code.len; c_keep(id); if code.len > from { format(code, "r.r", k - 1, ";"); } } } code.push('}');
}
fn c_jump(label: i64) { format(code, "goto B", label, ";"); }
fn c_check(o: const Op&) {
    code.append("if(!"); c_operand(o.a); code.push(')'); c_stop(o);
}
fn c_stop(o: const Op&) { format(code, if o.b >= 0 { "g_outside(" } else { "g_stop(" }, o.imm, "ull"); if o.b >= 0 { code.push(','); c_operand(o.b); code.push(','); c_operand(o.c); } code.append(");"); }
fn c_leave() {
    if frame_local >= 0 { code.append("G_LEAVE("); c_local(frame_local); code.append(");"); } if stacks_local >= 0 { code.append("g_top="); c_local(stacks_local); code.append(";"); }
}
fn c_function(x: i32) {
    let type_index = signature_of_instance(x); let s = signatures[type_index]; find_uses(); plan(); find_addresses(); code.clear(); code_holes.clear(); held_at = 0; let n = ops.len;
    param_count = s.params as i32; local_count = param_count; local_kinds.clear(); free_locals.clear(); free_locals.resize(param_count, -1);
    for i in 0..4 { free_heads[i] = -1; } releases.clear(); releases.resize(n + 1, -1); release_list.clear(); frame_local = -1; stacks_local = -1; pointers.clear();
    if uses[frame_op].count > 0 { frame_local = new_local(W64); code.append("G_FRAME("); c_local(frame_local); format(code, ",", frame_max + 15 & ~15, ");\n"); }
    if uses[stacks_op].count > 0 { stacks_local = new_local(W64); c_local(stacks_local); code.append("=g_top;g_top+="); c_hole(0, stack_max << 33 | 1); code.append(";if(g_top>g_end)g_deep();\n"); }
    for i in 0..n {
        let o = ops[i]; let c = o.code; let at = i as i32;
        if uses[i].count > 0 && uses[i].home != -2 && !(c >= O_I32 && c <= O_F64) {
            let from = code.len;
            if c == O_SET { if uses[o.a].home != o.imm { let l = slot_local(o.imm); c_local(l); code.push('='); c_operand(o.a); code.push(';'); } }
            else if c == O_CALL { let held = held_by(at); if held >= 0 { c_stacks(held); } c_call(at); if held >= 0 { c_stacks(stack_max); } }
            else if c >= O_STORE && c <= 0x3e { format(code, "S", c, "("); c_address(o.a, o.imm); code.push(','); c_operand(o.b); code.append(");"); }
            else if c == O_LOOP { format(code, "B", o.imm, ":;"); }
            else if c == O_END { if o.kind == 0 { format(code, "B", o.imm, ":;"); } }
            else if c == O_BR { c_jump(o.imm); }
            else if c == O_BR_IF { code.append("if("); c_operand(o.a); code.append(")"); c_jump(o.imm); }
            else if c == O_SWITCH { code.append("switch("); c_operand(o.a); code.append("){"); for k in 0..o.c { format(code, "case ", k, ":"); c_jump(op_args[o.b + k]); } code.append("default:"); c_jump(o.imm); code.push('}'); }
            else if c == O_RETURN {
                c_leave(); code.append("return");
                if o.b == 1 { code.push(' '); c_operand(op_args[o.a]); } else if o.b > 1 { code.push('('); c_results(code, signature_bytes[s.start + s.params..s.start + s.params + s.results]); code.append("){"); for k in 0..o.b { if k > 0 { code.push(','); } c_operand(op_args[o.a + k]); } code.push('}'); }
                code.push(';');
            }
            else if c == O_CHECK { c_check(o); }
            else if c == O_COPY { code.append("g_copy("); c_operand(o.a); code.push(','); c_operand(o.b); code.push(','); c_operand(o.c); code.append(");"); }
            else if c == O_FILL { code.append(if o.imm == 1 { "g_discard(" } else if o.imm == 2 { "g_trim(" } else { "g_fill(" }); c_operand(o.a); code.push(','); c_operand(o.b); code.push(','); c_operand(o.c); code.append(");"); }
            else if c == O_STOP { c_stop(o); }
            else if c == O_UNREACHABLE { code.append("__builtin_trap();"); }
            else if c < O_PARAM && !has_effect(c) || c == O_TRUNCATE { if c == O_GET && !uses[i].stays { } else if is_pointer(at) && uses[at].last > at {
                    let l = new_local(W64); release_at(uses[at].last, l); format(code, "P", l, "="); c_sum(o); format(code, ";v", l, "="); c_value(at); code.push(';'); uses[at].local = l; mark_pointer(l);
                } else { c_keep(at); if code.len > from { c_value(at); code.push(';'); } } }
            if code.len > from { code.push('\n'); }
        }
        var r = releases[i];
        while r >= 0 { let l = release_list[r].local; let k = kind_index(local_kinds[l - param_count]); free_locals[l] = free_heads[k]; free_heads[k] = l; r = release_list[r].next; }
    }
    c_leave(); if s.results > 0 { code.append("__builtin_unreachable();"); } code.append("}\n");
    head.clear(); for k in [W32, W64, WF32, WF64] { var first = true; for l, i in local_kinds { if l == k { if first { head.append(c_type(k)); } format(head, if first { " v" } else { ",v" }, param_count + i, "=0"); first = false; } } if !first { head.append(";\n"); } }
    for l, i in pointers { format(head, if i == 0 { "u8 *P" } else { ",*P" }, l, "=0"); } if pointers.len > 0 { head.append(";\n"); }
    lock(); let start = codes.len; codes.append(code); let first_hole = holes.len; holes.append(code_holes); let locals = heads_code.len; heads_code.append(head);
    made[instances[x].symbol] = Made { instance: x, stacks: if uses[stacks_op].count > 0 { stack_max } else { 0 }, start: start as i32, end: codes.len as i32, first_hole: first_hole as i32, last_hole: holes.len as i32, type_index: type_index as i32, locals: locals as i32, locals_end: heads_code.len as i32, frame: if uses[frame_op].count > 0 { frame_max } else { 0 } }; unlock();
}

// ---- the whole program --------------------------------------------------------------------------

// Parts of the functions that go into one unit each, and for each function its own part
// and the first and last one that names it: if that is one unit, C can see it as its own.
let PIECES: i64 = 840;
struct Piece { own: i64, first: i64, last: i64 }
var pieces: Piece[>..] = [];
fn name_from(x: i64, part: i64) { let p: Piece& = pieces[x]; p.first = min(p.first, part); p.last = max(p.last, part); }
fn find_parts() {
    var total = 1; for x in order { total += (made[x].end - made[x].start) as i64; } var at = 0; pieces.resize(made.len, Piece { 0, 0, 0 });
    for x in order { let own = at * PIECES / total; pieces[x] = Piece { own, own, own }; at += (made[x].end - made[x].start) as i64; }
    for x in order { for h in holes[made[x].first_hole..made[x].last_hole] { if h.far < 0 && h.target >= 0 { name_from(instances[h.target].symbol, pieces[x].own); } } }
    name_from(0, 0); if worker_entry >= 0 { name_from(instances[worker_entry].symbol, 0); } for e in exported { name_from(instances[e.instance].symbol, PIECES - 1); }
}
var several: Signature[>..] = [];
// C gives back several values as a struct. Each list of their types is declared once.
fn c_several(s: Signature) {
    if s.results < 2 { return; } let list = signature_bytes[s.start + s.params..s.start + s.params + s.results]; for o in several { if same(signature_bytes[o.start + o.params..o.start + o.params + o.results], list) { return; } } several.push(s);
    out.append("typedef struct{"); for k, i in list { format(out, c_type(k), " r", i, ";"); } out.push('}'); c_results(out, list); out.append(";\n");
}
fn c_head(x: i32) {
    let m = made[x]; let s = signatures[m.type_index]; c_results(out, signature_bytes[s.start + s.params..s.start + s.params + s.results]); format(out, " fn", numbers[x], "(");
    for i in 0..s.params { format(out, if i > 0 { "," } else { "" }, c_type(signature_bytes[s.start + i]), " v", i); } if s.params == 0 { out.append("void"); } out.push(')');
}
fn c_string(s: const u8[:]) {
    out.push('"'); var digits = false;
    for b in s {
        if b == '"' || b == '\\' { out.push('\\'); out.push(b); digits = false; } else if b >= 32 && b < 127 && b != '?' && !(digits && b >= '0' && b <= '9') { out.push(b); digits = false; }
        else { out.push('\\'); if b >= 64 { out.push('0' + (b >> 6)); } if b >= 8 { out.push('0' + (b >> 3 & 7)); } out.push('0' + (b & 7)); digits = b < 64; }
    }
    out.push('"');
}
fn c_address_of(v: i64) { let s = statics[place_number(v)]; let o = place_offset(v); if s.kind == P_NUMBER { format(out, s.address, "ull"); return; } if s.kind == P_SHARED { format(out, "(G_T+", s.address + o, "ull)"); return; } if s.kind == P_ARRAY { format(out, "(g_room+", s.address, "*G_STRIDE+", o, "ull)"); } else if s.kind == P_LARGE { format(out, "(G_M+", (laid.len + 79 & -64) + s.address + o, "ull)"); } else { format(out, "(G_M+", s.address - STATIC_START + o, "ull)"); } }
// ---- functions of another language ----------------------------------------------------------------

var c_structs: i32[>..] = [];
// Number of a type that C has to know as a struct, or -1 for one that it has itself.
fn c_struct(t: i32) -> i64 { for s, k in c_structs { if s == t { return k; } } return -1; }
fn is_tag(t: i32) -> bool { return types[t].class == C_ENUM && types[t].size == types[tag_type(t)].size; }
recursive fn c_declare(t: i32) {
    let c = types[t].class; if c == C_FIXED { c_declare(types[t].a); return; } if c != C_STRUCT && c != C_ENUM || is_tag(t) || c_struct(t) >= 0 { return; }
    if c == C_STRUCT { for f in types[t].fields..types[t].fields + types[t].field_count { c_declare(fields[f].type_id); } }
    out.append("typedef struct{"); if c == C_ENUM { format(out, "u8 b[", types[t].size, "];"); }
    else {
        var at = 0; for f in types[t].fields..types[t].fields + types[t].field_count { let ft = fields[f].type_id; let several = types[ft].class == C_FIXED; c_gap(out, "u8", fields[f].offset, at); at = fields[f].offset + types[ft].size; c_name(out, if several { types[ft].a } else { ft }); format(out, " m", f - types[t].fields); if several { format(out, "[", types[ft].count, "]"); } out.push(';'); }
        c_gap(out, "u8", types[t].size, at);
    }
    format(out, "}T_", c_structs.len, ";\n"); c_structs.push(t);
}
// Bytes of a struct that no field has.
fn c_gap(to: u8[>..]&, byte: const u8[:], place: i64, from: i64) { if place > from { format(to, byte, " gs_pad", from, "[", place - from, "]; "); } }
fn c_name(to: u8[>..]&, given: i32) {
    var t = given; if types[t].class == C_PLAIN && t >= TY_FIRST { t = types[t].base; } if is_tag(t) { t = tag_type(t); } let c = types[t].class;
    if t <= TY_F64 { to.append(if t == TY_VOID { "void" } else if t == TY_BOOL { "u8" } else { name_text(K_BOOL as i64 - 128 + t - 1) }); } else if c == C_SLICE { to.append("sl_u8"); } else if c == C_REF { to.append(if types[types[t].a].class == C_GROW { "gs_rref" } else { "void*" }); } else { format(to, "T_", c_struct(t)); }
}
// The name of the library that a function is in, -1 without one.
fn library_of(f: i64) -> i32 { for l in library_functions { if f >= l.first && f < l.last { return l.name; } } return -1; }
fn is_identifier(name: const u8[:]) -> bool { for c, i in name { if c >= 128 || class_of(c) != 1 || i == 0 && c >= '0' && c <= '9' { return false; } } return name.len > 0; }
fn uses_library() -> bool { for h in host_imports { if library_of(instances[h.instance].f) >= 0 { return true; } } return false; }
// Opens the libraries before anything else runs. Each function has a place for its address.
fn c_libraries() {
    var names_of: i32[>..] = []; var bound: u8[>..] = []; var count = 0;
    for place in host_imports.len { for p, k in import_place { if p == place {
        let f: i64 = instances[host_imports[k].instance].f; let library = library_of(f); if library < 0 { continue; }
        var at = 0; while at < names_of.len && names_of[at] != library { at++; } if at == names_of.len { names_of.push(library); }
        format(out, if count == 0 { "static void g_libraries(void){\n" } else { "" }, "extern void *g_dlsym_", place, ";\n"); format(bound, "{", at, ",\"", name_text(host_imports[k].name), "\",&g_dlsym_", place, "},\n"); count++;
    } } }
    out.append("static const gs_dllib libraries[]={\n"); for l in names_of { out.push('{'); c_string(name_text(l)); out.append(",NULL,NULL,NULL},\n"); }
    format(out, "};\nstatic const gs_dlbind bindings[]={\n", bound, "};\ngs_dl_bind(libraries,", names_of.len, ",bindings,", count, ");\n}\n");
}
// What a program calls gets its values as gosling has them, and gives them as C wants them.
fn c_import(k: i64, place: i64) {
    let x = host_imports[k].instance; let f: i64 = instances[x].f; let name = name_text(host_imports[k].name); let library = library_of(f); let known = library < 0 && name.len > 3 && same(name[..3], "gs_");
    let r = instances[x].results; let result: i32 = if r >= 0 && type_lists[r] > 0 { type_lists[r + 1] } else { TY_VOID }; c_declare(result); var back: u8[>..] = []; c_name(back, result);
    var types_text: u8[>..] = []; var one: u8[>..] = []; var before: u8[>..] = []; var given: u8[>..] = []; var at = 0;
    for i in 0..fns[f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; let c = types[t].class; c_declare(t); one.clear(); c_name(one, t); if i > 0 { types_text.push(','); given.push(','); } types_text.append(one);
        if c == C_SLICE { format(given, "(sl_u8){(u8*)v", at, ",(i64)v", at + 1, "}"); at += 2; }
        else if c == C_REF && types[types[t].a].class == C_GROW { format(before, "gs_stack s", i, "={(u8*)L41(v", at, ")+L41(v", at, "+8)*", types[types[types[t].a].a].size, "};"); format(given, "(gs_rref){(gs_rhdr*)v", at, ",&s", i, "}"); at++; }
        else if c == C_REF { format(given, "(void*)v", at); at++; } else if t <= TY_F64 || c == C_PLAIN { format(given, "(", one, ")v", at); at++; }
        else if !by_leaves(t) { format(given, "*(", one, "*)v", at); at++; }
        else { format(before, one, " a", i, ";"); for j in 0..leaf_count(t) { let l = leaves[types[t].leaves + j]; format(before, "S", store_code(l.type_id), "((u64)&a", i, "+", l.offset, ",v", at, ");"); at++; } format(given, "a", i); }
    }
    if library >= 0 { format(out, "G_FN void *g_dlsym_", place, ";\n"); } else if !known { if is_identifier(name) { format(out, "#ifdef GOOSE_C_HEADERS\n#define y_", place, " ", name, "\n#else\n"); } format(out, "extern ", back, " y_", place, "(", if types_text.len > 0 { types_text[..] } else { "void" }, ")__asm__(G_SYMBOL(\"", name, "\"));\n"); if is_identifier(name) { out.append("#endif\n"); } }
    let si = signature_of_instance(x); let s = signatures[si]; let kinds = signature_bytes[s.start + s.params..s.start + s.params + s.results];
    out.append("static "); c_results(out, kinds); format(out, " x_", place, "("); for i in 0..s.params { format(out, if i > 0 { "," } else { "" }, c_type(signature_bytes[s.start + i]), " v", i); } out.append(if s.params == 0 { "void){" } else { "){" }); out.append(before);
    var call: u8[>..] = []; if known { call.append(name); } else if library >= 0 { format(call, "((", back, "(*)(", if types_text.len > 0 { types_text[..] } else { "void" }, "))g_dlsym_", place, ")"); } else { format(call, "y_", place); } format(call, "(", given, ")");
    if result == TY_VOID { format(out, call, ";}\n"); return; }
    if !types[result].flat { format(out, "*(", back, "*)v", s.params - 1, "=", call, ";}\n"); return; }
    if result <= TY_F64 || types[result].class == C_PLAIN || types[result].class == C_REF { format(out, "return ("); out.append(c_type(kinds[0])); format(out, ")", call, ";}\n"); return; }
    format(out, back, " r=", call, ";return ("); c_results(out, kinds); out.append("){"); for j in 0..leaf_count(result) { let l = leaves[types[result].leaves + j]; format(out, if j > 0 { "," } else { "" }, "L", load_code(l.type_id), "((u64)&r+", l.offset, ")"); } out.append("};}\n");
}
let RT_HEAD: const u8[:] = embed_file("../native/runtime/runtime.h"); let RT_BODY: const u8[:] = embed_file("../native/runtime/runtime_impl.h"); let RT_THREADS: const u8[:] = embed_file("../native/runtime/runtime_threads.h");
let UNITS: const u8[:] = embed_file("../native/units.h"); let RT_UNIT: const u8[:] = embed_file("../native/runtime_unit.h");
let RT_MORE: const u8[:] = embed_file("../native/runtime/runtime_ext.h"); let RT_OS: const u8[:] = embed_file("../native/runtime/runtime_os.h"); let PROGRAM: const u8[:] = embed_file("program.h");
// What a program of C says in other words, the ones of Goose.
struct Words { number: i64, text: const u8[:] }
let NATIVE_REASONS: Words[6] = [Words { 12, "integer overflow in division" }, Words { 29, "pop_n count negative or beyond the array's length" }, Words { 3, "pop on empty array" }, Words { 6, "assert failed" }, Words { 7, "relative reference offset overflow" }, Words { 11, "queue limit of zero or less" }];
let PRAGMA: const u8[:] = "#pragma pack(push,1)\n"; let PRAGMA_END: const u8[:] = "#pragma pack(pop)\n";
let RT_TYPES: const u8[:] = """
#ifndef GS_RUNTIME_OBJECT
#pragma pack(push, 1)
typedef struct { uint8_t *base; int64_t len; } gs_rhdr;
typedef struct { gs_rhdr *hdr; gs_stack *stk; } gs_rref;
typedef struct { uint8_t *data; int64_t len; } sl_u8;
#pragma pack(pop)
#endif
""";
// Goose's runtime: in the only unit, or in one of its own.
fn c_runtime() {
    for part in [RT_HEAD, "\n", RT_TYPES, "#if !defined(GS_SEPARATE_RUNTIME) || defined(G_RUNTIME_UNIT)\n", RT_BODY, RT_THREADS, "\n#endif\n", RT_MORE, "\n#if !defined(GS_SEPARATE_RUNTIME) || defined(G_RUNTIME_UNIT)\n", RT_OS, "\n#endif\n#ifdef G_RUNTIME_UNIT\n", RT_UNIT, "\n#else /* program units */\n"] { out.append(part); out.append("\n"); }
}
// The same as a file, for programs that --own-runtime leaves without it.
fn only_runtime() { out.append("#define G_RUNTIME_UNIT 1\n"); out.append(C_START); out.append(UNITS); c_runtime(); out.append("#endif\n"); }
let C_START: const u8[:] = "#ifndef _WIN32\n#define _GNU_SOURCE 1\n#endif\n#pragma STDC FP_CONTRACT OFF\n";
fn link_c() {
    if !stride_given && !all.near { STACK_STRIDE = 0x80000000; } circular = false; let most = deepest(); fill_places(); find_import_places(); find_parts();
    out.append(C_START); out.append("#ifdef GS_STACK_RESERVE\n#define GS_ROOM GS_STACK_RESERVE\n#endif\n"); if own_runtime { out.append("#define GS_SEPARATE_RUNTIME 1\n"); } out.append(UNITS);
    format(out, "#ifndef G_RUNTIME_UNIT\n#define GS_NEED_THREADS ", all.queues as i64, "\n#endif\n");
    if own_runtime { out.append(RT_HEAD); out.append("\n#ifndef G_RUNTIME_UNIT\n"); out.append(RT_TYPES); out.append(RT_MORE); } else { c_runtime(); }
    // Headers of C that declare what the program calls can be put here.
    out.append("\n/* GOOSE_C_HEADERS */\n");
    format(out, "#define G_LIBRARIES ", uses_library() as i64, "\n#define G_HOST ", for_host as i64, "\n#define G_THREADS ", if all.queues { static_numbers + 1 } else { 0 }, "\n#define G_NEAR ", all.near as i64, "\n#ifdef GS_ROOM\n#define G_STRIDE ((u64)(GS_ROOM)+4095&~4095ull)\n#else\n#define G_STRIDE ", STACK_STRIDE, "ull\n#endif\n#define G_GLOBAL_STACKS ", static_stacks, "\n#define G_STACKS ", static_stacks + most + 1 + (if circular { if all.queues { 1024 } else { 4096 } } else { 0 }), "\n#define G_FILES ", sources.len + 1, "\n#define G_TEXTS ", shared_texts.len + 1, "\n#define G_IMAGE ", laid.len + 1, "\n#define G_BYTES ", if large_bytes > 0 { (laid.len + 79 & -64) + large_bytes } else { laid.len + 1 }, if large_bytes > 0 { "ull\n" } else { "\n" });
    out.append(PROGRAM);
    several.clear(); for x in order { c_several(signatures[made[x].type_index]); } for h in host_imports { let k = signature_of_instance(h.instance); c_several(signatures[k]); }
    for x in order {
        let p = pieces[x]; if p.first == p.last { out.append("static "); } else { format(out, "#if G_LOCAL(", p.own, ",", p.first, ",", p.last, ")\nstatic\n#else\nG_FN\n#endif\n"); } c_head(x); out.append(";\n");
    }
    out.append("#if G_FIRST_UNIT\nstatic const char*const g_reasons[]={"); for r, i in REASONS { var text = r; for w in NATIVE_REASONS { if w.number == i { text = w.text; } } c_string(text); out.push(','); } out.append("0};\n");
    format(out, "static const char*const g_files[]={"); for i in sources.len { c_string(path_of(i)); out.push(','); } out.append("0};\n");
    out.append("G_SHARED const u8 g_texts[]="); c_string(shared_texts); out.append(";\nstatic const u8 g_image[]="); c_string(laid); out.append(";\n"); c_places();
    out.append("void g_start(void){fn0();}\n"); if all.queues { format(out, "void g_work(u32 id,u64 at,u32 size){g_worker=1;fn", numbers[instances[worker_entry].symbol], "(id,at,size);}\n"); }
    out.append(if uses_library() { "#else\n#undef G_FN\n#define G_FN extern __attribute__((visibility(\"hidden\")))\n#endif\n" } else { "#endif\n" }); out.append(PRAGMA); for place in host_imports.len { for p, k in import_place { if p == place { c_import(k, place); } } } out.append(PRAGMA_END); if uses_library() { out.append("#if G_FIRST_UNIT\n"); c_libraries(); out.append("#endif\n"); }
    var part = -1;
    for x in order {
        if pieces[x].own != part { if part >= 0 { out.append("#endif\n"); } part = pieces[x].own; format(out, "#if G_IN_UNIT(", part, ")\n"); }
        let m = made[x]; c_head(x); out.append("{\n"); out.append(heads_code[m.locals..m.locals_end]); var at: i64 = m.start;
        for k in m.first_hole..m.last_hole {
            let h = holes[k]; out.append(codes[at..m.start + h.at]); at = m.start + h.at;
            if h.far >= 0 { if is_place(h.far) { c_address_of(h.far); } else if h.far >> 33 < WIDE { format(out, "(", h.far >> 33, "*G_STRIDE/", h.far & 0x1ffffffff, ")"); } else { format(out, far_value(h.far), "ull"); } }
            else if h.target >= 0 { format(out, "fn", numbers[instances[h.target].symbol]); } else if h.target == H_RESULT { out.append("g_ends_with"); } else if h.target < H_BASE + HOST_COUNT { format(out, "h_", HOST[h.target - H_BASE].name); } else { format(out, "x_", import_place[-1 - h.target]); }
        }
        out.append(codes[at..m.end]);
    }
    out.append("#endif\n"); if exported.len > 0 { format(out, "#if G_IN_UNIT(", PIECES - 1, ")\n"); c_exports(); out.append("#endif\n"); } out.append("#endif\n");
}
// ---- as a part of another program ---------------------------------------------------------------

// The C header for it, with the names of the source.
var header: u8[>..] = []; var header_structs: i32[>..] = [];
fn h_name(to: u8[>..]&, given: i32) {
    var t = given; if types[t].class == C_PLAIN && t >= TY_FIRST { t = types[t].base; } if is_tag(t) { t = tag_type(t); } let c = types[t].class;
    if t <= TY_F64 { to.append(if t == TY_VOID { "void" } else if t == TY_BOOL { "uint8_t" } else if t == TY_F32 { "float" } else if t == TY_F64 { "double" } else { "" }); if t > TY_BOOL && t < TY_F32 { let name = name_text(K_BOOL as i64 - 128 + t - 1); to.append(if name[0] == 'u' { "uint" } else { "int" }); to.append(name[1..]); to.append("_t"); } }
    else if c == C_SLICE { to.append("gs_slice"); } else if c == C_REF { to.append("void *"); } else { var name: u8[>..] = []; type_text(t, name); var gap = false; for b in name { let plain = b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z' || b >= '0' && b <= '9' || b == '_'; if plain { to.push(b); } else if !gap { to.push('_'); } gap = !plain; } }
}
recursive fn h_declare(t: i32) {
    let c = types[t].class; if c == C_FIXED { h_declare(types[t].a); return; } if c != C_STRUCT && c != C_ENUM || is_tag(t) { return; } for s in header_structs { if s == t { return; } }
    header_structs.push(t); if c == C_STRUCT { for f in types[t].fields..types[t].fields + types[t].field_count { h_declare(fields[f].type_id); } }
    header.append("typedef struct { "); if c == C_ENUM { format(header, "uint8_t bytes[", types[t].size, "];"); }
    else {
        var at = 0; for f in types[t].fields..types[t].fields + types[t].field_count { let ft = fields[f].type_id; let several = types[ft].class == C_FIXED; c_gap(header, "uint8_t", fields[f].offset, at); at = fields[f].offset + types[ft].size; h_name(header, if several { types[ft].a } else { ft }); format(header, " ", name_text(fields[f].name)); if several { format(header, "[", types[ft].count, "]"); } header.append("; "); }
        c_gap(header, "uint8_t", types[t].size, at);
    }
    header.append("} "); h_name(header, t); header.append(";\n");
}
fn c_exports() {
    header.append("#pragma once\n#include <stdint.h>\ntypedef struct { void *data; int64_t len; } gs_slice;\n"); header.append(PRAGMA);
    for e in exported { let x = e.instance; let count = fns[instances[x].f].param_count; for i in 0..count { h_declare(type_lists[instances[x].params + 1 + i]); } h_declare(returned_by(x)); }
    header.append(PRAGMA_END); header.append("#ifdef __cplusplus\nextern \"C\" {\n#endif\nvoid goose_init(int argc, char **argv);\nvoid goose_exit(void);\n");
    out.append(PRAGMA); for e in exported { c_export(e.instance, name_text(e.name)); } out.append(PRAGMA_END); header.append("#ifdef __cplusplus\n}\n#endif\n");
}
fn returned_by(x: i32) -> i32 { let r = instances[x].results; return if r >= 0 && type_lists[r] > 0 { type_lists[r + 1] } else { TY_VOID }; }
// Gets its values as C has them, and gives them as gosling wants them.
fn c_export(x: i32, name: const u8[:]) {
    let result = returned_by(x); c_declare(result); let bytes = types[result].class == C_SLICE; var head: u8[>..] = []; var given: u8[>..] = []; var plain: u8[>..] = [];
    for i in 0..fns[instances[x].f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; let c = types[t].class; c_declare(t); if i > 0 { head.append(","); plain.append(", "); given.push(','); } c_name(head, t); format(head, " a", i); h_name(plain, t); format(plain, if c == C_REF { "arg" } else { " arg" }, i);
        if c == C_SLICE { format(given, "(u64)a", i, ".data,(u64)a", i, ".len"); } else if c == C_REF { format(given, "(u64)a", i); } else if t <= TY_F64 || c == C_PLAIN { c_given(given, t, i); }
        else if !by_leaves(t) { format(given, "(u64)&a", i); } else { for j in 0..leaf_count(t) { let l = leaves[types[t].leaves + j]; format(given, if j > 0 { "," } else { "" }, "L", load_code(l.type_id), "((u64)&a", i, "+", l.offset, ")"); } }
    }
    if bytes { head.append(if head.len > 0 { ",i64*len" } else { "i64*len" }); plain.append(if plain.len > 0 { ", int64_t *gs_export_len" } else { "int64_t *gs_export_len" }); }
    if bytes { header.append("const uint8_t *"); } else { h_name(header, result); if types[result].class != C_REF { header.push(' '); } } format(header, name, "(", if plain.len > 0 { plain[..] } else { "void" }, ");\n");
    let si = signature_of_instance(x); let s = signatures[si]; let kinds = signature_bytes[s.start + s.params..s.start + s.params + s.results]; let fn_number = numbers[instances[x].symbol];
    for at in 0..2 { if at == 1 { out.append("G_EXPORT "); } if bytes { out.append("const u8*"); } else { c_name(out, result); } format(out, " e_", fn_number, "(", if head.len > 0 { head[..] } else { "void" }, ")"); if at == 0 { format(out, "__asm__(G_SYMBOL(\"", name, "\"));\n"); } }
    out.append("{G_ENTER ");
    if bytes { out.append("if(!len)gs_panic(\"exported slice length pointer is null\");"); }
    var call: u8[>..] = []; format(call, "fn", fn_number, "(", given); let done = ";G_LEFT ";
    if result == TY_VOID { format(out, call, ")", done, "}\n"); return; }
    if !types[result].flat { c_name(out, result); format(out, " r;", call, if given.len > 0 { "," } else { "" }, "(u64)&r)", done, "return r;}\n"); return; }
    c_results(out, kinds); format(out, " r=", call, ")", done);
    if bytes { out.append("*len=(i64)r.r1;return (const u8*)r.r0;}\n"); return; }
    if result <= TY_F64 || types[result].class == C_PLAIN || types[result].class == C_REF { out.append("return ("); c_name(out, result); out.append(")r;}\n"); return; }
    c_name(out, result); out.append(" v;"); for j in 0..leaf_count(result) { let l = leaves[types[result].leaves + j]; format(out, "S", store_code(l.type_id), "((u64)&v+", l.offset, ",r"); if kinds.len > 1 { format(out, ".r", j); } out.append(");"); } out.append("return v;}\n");
}
// A number of C as gosling keeps it: small ones in 32 bits, with their sign.
fn c_given(to: u8[>..]&, given: i32, i: i64) {
    var t = given; if types[t].class == C_PLAIN && t >= TY_FIRST { t = types[t].base; } if is_tag(t) { t = tag_type(t); }
    if t == TY_BOOL { format(to, "(u32)(a", i, "!=0)"); } else if t >= TY_F32 { format(to, "a", i); } else if types[t].size == 8 { format(to, "(u64)a", i); } else if is_signed(t) { format(to, "(u32)(i32)a", i); } else { format(to, "(u32)a", i); }
}
// Addresses in the image are filled in when the program starts.
fn c_places() {
    out.append("static void g_places(void){\n");
    for n in placed { let s = statics[n]; var i = s.inner; while i >= 0 { let v = image_read(inners[i].at); if is_place(v) { format(out, "S55(G_M+", s.address - STATIC_START + inners[i].at - s.start, "ull,"); c_address_of(v); out.append(");\n"); } i = inners[i].next; } }
    out.append("}\n"); if !all.trims { return; }
    // What growable arrays had once: behind those of the running functions, and behind the end of each global one.
    out.append("void g_trim(u64 a, u32 b, u64 c){(void)a;(void)b;(void)c;g_discard(g_top,0,g_end-g_top);\n"); for n in placed { let s = statics[n]; if s.step > 0 { format(out, "g_rest(G_M+", s.address - STATIC_START, "ull,", s.step, ");\n"); } } out.append("}\n");
}
