// Values as bytes, in one of two forms. `wired` is the one between threads: all
// numbers as they are in memory, lengths as i64. The other one is the language's
// own form, of `to_bytes`, `from_bytes` and `bytes_of`: lengths take as many bytes as
// their type says, arrays with a limit have room for all elements, a `varint` has
// seven bits in each byte, and a distance leads from its own place in the bytes to
// that of an element. Where that is the form in memory too, bytes are copied.
import call;

var wired: bool = false;
// Of the language's form: the array of the elements, and where each starts in the
// bytes. `first`: not all starts are known yet. `bad`: what to leave when the bytes
// aren't good. `holes`: the distances to write later: where, to which byte, which of `links`.
struct Form { base: i32 = -1, len: i32 = -1, element: i32 = -1, starts: Val = Val {}, first: bool = false, bad: i32 = -1, holes: Val = Val {}, from: i32 = -1 }
var form: Form = Form {};
var form_links: i32[>..] = [];

fn append_raw(out: Val, address: i32, size: i32, node: i64) {
    let w = view_of(out, node); grow_check(out, w, size, node); copy_bytes(binary(L_ADD, w.base, w.len), address, size); set_length(out, binary(L_ADD, w.len, size));
}
// The `size` lowest bytes of a number, or as few as it needs for 0.
fn append_number(out: Val, value: i32, size: i64, node: i64) {
    if size == 0 { let first = open_vals.len; open_vals.push(out); open_vals.push(value_of(TY_I64, value)); call_named(intern("rt::write_number") as i32, first, node); open_vals.resize(first); return; }
    let w = view_of(out, node); grow_check(out, w, const64(size), node); let t = sized(size); store(binary(L_ADD, w.base, w.len), 0, t, w.alias, widened(value, TY_I64, t)); set_length(out, add64(w.len, size));
}
fn append_word(out: Val, value: i32, node: i64) { let w = view_of(out, node); grow_check(out, w, const64(1), node); store(binary(L_ADD, w.base, bytes_of_count(w.len, TY_I64)), 0, TY_I64, w.alias, value); set_length(out, add64(w.len, 1)); }
fn append_zeros(out: Val, size: i32, node: i64) {
    let w = view_of(out, node); grow_check(out, w, size, node); put_effect(O_FILL, 0, binary(L_ADD, w.base, w.len), const32(0), size); forget_memory(); set_length(out, binary(L_ADD, w.len, size));
}
fn is_hollow(t: i32) -> bool { let c = types[t]; return !wired && c.class == C_STRUCT && c.size == 0 && c.count == 0; }
fn sized(size: i64) -> i32 { return if size == 1 { TY_U8 } else if size == 2 { TY_U16 } else if size == 4 { TY_U32 } else { TY_I64 }; }
// The bytes in front of an array that say its length. 0: as few as that needs.
fn prefix_size(t: i32) -> i64 {
    let c = types[t]; if wired || c.kept == KEPT_U64 { return 8; } if c.kept == KEPT_VARINT { return 0; }
    let most = if c.count < 0 { 1 << 32 } else if c.class == C_LIMITED { c.count as i64 } else if c.count == 0 { 1 << 32 } else { c.count as i64 }; return if most < 256 { 1 } else if most < 65536 { 2 } else { 4 };
}
// Whether the bytes in memory are those of the form.
recursive fn is_raw(t: i32) -> bool {
    let c: const Type& = types[t]; if wired { return !c.owner; } if t < TY_FIRST { return true; } if c.owner || c.class == C_LIMITED || c.kept != 0 && !(c.class == C_ENUM && c.flat) || is_link(t) { return false; }
    if c.class == C_FIXED { return is_raw(c.a); }
    if c.class == C_STRUCT { return c.count == 0 && c.size > 0 && has_raw_fields(t); }
    if c.class == C_ENUM { for i in c.fields..c.fields + c.field_count { if variants[i].payload >= 0 && !has_raw_fields(variants[i].payload) { return false; } } }
    return true;
}
// A variant alone has room for its number in memory, but not in the form.
recursive fn has_raw_fields(t: i32) -> bool { let c: const Type& = types[t]; for f in c.fields..c.fields + c.field_count { if !is_raw(fields[f].type_id) { return false; } } return true; }
// The same for elements. Distances between them stay the same.
recursive fn is_raw_element(t: i32) -> bool {
    let c: const Type& = types[t]; if is_link(t) { return c.kept == 0; } if c.class == C_FIXED { return is_raw_element(c.a); } if c.class != C_STRUCT || c.count > 0 || c.size == 0 { return is_raw(t); }
    for f in c.fields..c.fields + c.field_count { if !is_raw_element(fields[f].type_id) { return false; } } return true;
}
// What a struct is made of: a field, or so many bytes of a `pad`. One without a number
// aligns the field behind it, where an array counts as 24 bytes, as in the older
// compiler. Behind a varint it has none.
struct Bit { field: i64, size: i64 = 0 }
var in_struct: Bit[>..] = [];
recursive fn pieces_of(t: i32) -> i64 {
    let c = types[t]; var f: i64 = globals[c.def].first; if c.count > 0 { for i in 1..c.count { f = nodes[f].next; } f = nodes[f].b; }
    let from = work.len; var p = f; var k: i64 = c.fields; while p >= 0 { if (nodes[p].flags & F_PADDING) != 0 { work.push(TY_VOID); } else { work.push(fields[k].type_id); k++; } p = nodes[p].next; }
    var at = 0; k = c.fields; var i = 0;
    while f >= 0 {
        i++; var size = 0;
        if (nodes[f].flags & F_PADDING) != 0 { size = if (nodes[f].flags & F_EARLY) == 0 { nodes[f].value } else if at < 0 { 0 } else { aligning(f, work[from + i..], at) }; if size > 0 { in_struct.push(Bit { -1, size }); } }
        else { in_struct.push(Bit { k }); size = pad_size(fields[k].type_id); k++; }
        at = if at < 0 || size < 0 { -1 } else { at + size }; f = nodes[f].next;
    }
    work.resize(from); return at;
}
fn link_size(t: i32) -> i64 { let c = types[t]; return if c.kept == KEPT_VARINT { 0 } else if c.kept > KEPT_BITS { (c.kept - KEPT_BITS) as i64 } else { c.count }; }
recursive fn pad_size(t: i32) -> i64 {
    let c = types[t]; let size = form_size(t); if size >= 0 { return size; } if c.class == C_PLAIN || is_link(t) { return -1; } if c.class == C_FIXED { return c.count * pad_size(c.a); } if c.class == C_GROW { return 24; }
    if c.class == C_STRUCT { let low = in_struct.len; let all = pieces_of(t); in_struct.resize(low); return if all < 0 { 24 } else { all }; }
    var all = 24; for i in c.fields..c.fields + c.field_count { if variants[i].payload >= 0 && form_size(variants[i].payload) < 0 { all = (all + 3 & ~3) + pad_size(variants[i].payload); } } return all + 3 & ~3;
}
// How many bytes every value of a type has, or -1 if that differs.
recursive fn form_size(t: i32) -> i64 {
    let c = types[t]; if is_raw(t) { return c.size; } if is_link(t) { return if c.kept == KEPT_VARINT { -1 } else { link_size(t) }; } if c.class == C_PLAIN || c.class == C_GROW { return -1; }
    if c.class == C_STRUCT { let low = in_struct.len; pieces_of(t); var all = 0; for i in low..in_struct.len { let one = in_struct[i]; let size = if one.field >= 0 { form_size(fields[one.field].type_id) } else { one.size }; all = if all < 0 || size < 0 { -1 } else { all + size }; } in_struct.resize(low); return if all == 0 && c.count == 0 { 1 } else { all }; }
    if c.class == C_FIXED || c.class == C_LIMITED { let size = form_size(c.a); return if size < 0 { -1 } else { size * c.count + (if c.class == C_LIMITED { prefix_size(t) } else { 0 }) }; }
    if c.kept != 0 { return -1; } var most = 0; for i in c.fields..c.fields + c.field_count { if variants[i].payload >= 0 { most = max(most, form_size(variants[i].payload)); } } return types[tag_type(t)].size + most;
}
// The fewest bytes that a value has.
recursive fn least_size(t: i32) -> i64 {
    let c = types[t]; let size = form_size(t); if size >= 0 { return size; } if c.class == C_PLAIN || is_link(t) { return 1; } if c.class == C_FIXED { return c.count * least_size(c.a); }
    if c.class == C_GROW { return if c.count < 0 { 8 } else { max(prefix_size(t), 1) }; }
    if c.class == C_STRUCT { let low = in_struct.len; pieces_of(t); var all = 0; for i in low..in_struct.len { let one = in_struct[i]; all += if one.field >= 0 { least_size(fields[one.field].type_id) } else { one.size }; } in_struct.resize(low); return all; }
    return types[tag_type(t)].size;
}

// Writes a value as type `t`, which can say more about its form than the value does.
recursive fn write_form(out: Val, start: Val, t: i32, node: i64) {
    // An empty struct has no place in memory, but a byte here.
    var v = start; let c = types[t]; if c.size == 0 && wired { return; } if is_hollow(t) { append_zeros(out, const64(1), node); return; }
    if is_raw(t) {
        if v.kind != V_MEMORY { v = room_for(start.type_id); fill(v, start, node, true); }
        append_raw(out, address_of(v), const64(c.size), node); return;
    }
    if is_link(t) { write_distance(out, v, t, node); return; }
    if c.class == C_PLAIN { let x = leaf(v, 0); append_number(out, binary(L_XOR, binary(L_SHL, x, const64(1)), binary(L_SHRS, x, const64(63))), 0, node); return; }
    if c.class == C_STRUCT && !wired { let low = in_struct.len; pieces_of(t); for i in low..in_struct.len { let one = in_struct[i]; if one.field < 0 { append_zeros(out, const64(one.size), node); } else { write_form(out, part(v, one.field, node), fields[one.field].type_id, node); } } in_struct.resize(low); return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { write_form(out, part(v, f, node), fields[f].type_id, node); } return; }
    if c.class == C_FIXED { write_each(out, view_of(v, node), c.a, node); return; }
    if c.class == C_ENUM {
        let size = if wired { -1 } else { form_size(t) }; let from = view_of(out, node).len;
        append_raw(out, address_of(v), const64(types[tag_type(t)].size), node); let tag = tag_of(v);
        for i in c.fields..c.fields + c.field_count { if variants[i].payload >= 0 {
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false); write_form(out, inside(v, variants[i].payload), variants[i].payload, node); close_label(next);
        } } if size >= 0 { append_zeros(out, binary(L_SUB, binary(L_ADD, from, const64(size)), view_of(out, node).len), node); } return;
    }
    let w = view_of(v, node); let most = if c.class == C_LIMITED { const64(c.count) } else { capacity_of(v) };
    if c.class == C_GROW && c.count < 0 { append_number(out, most, if wired { 8 } else { 4 }, node); } append_number(out, w.len, prefix_size(t), node);
    if is_raw(c.a) { append_raw(out, w.base, bytes_of_count(w.len, c.a), node); } else { write_each(out, w, c.a, node); }
    if !wired && (c.class == C_LIMITED || c.count < 0) { append_zeros(out, binary(L_MUL, binary(L_SUB, most, w.len), const64(form_size(c.a))), node); }
}
recursive fn write_each(out: Val, w: View, t: i32, node: i64) {
    let i = new_slot(TY_I64); set_slot(i, const64(0)); let end = open_label(O_BLOCK); forget_slot(i); let again = open_loop();
    let at = get_slot(i); jump_if(end, binary(L_LTS, at, w.len), false); write_form(out, element(w, at), t, node); set_slot(i, add64(at, 1)); close_loop(again); close_label(end);
}
// How many bytes before the value the element starts, if the distance leads to a variant.
fn tag_before(t: i32) -> i64 { return if is_variant_of(types[t].a, form.element) { types[tag_type(form.element)].size } else { 0 }; }
fn write_distance(out: Val, v: Val, t: i32, node: i64) {
    let c = types[t]; let size = link_size(t); if form.first && size > 0 { append_number(out, const64(0), size, node); return; }
    let target = read_link(v, node); let here = view_of(out, node).len; let far = new_slot(TY_I64); set_slot(far, const64(0)); let done = open_label(O_BLOCK);
    if c.optional { jump_if(done, unary(L_EQZ, target), true); }
    // One that leads to no element written here leads out of the bytes.
    set_slot(far, binary(L_SUB, const64(-1), here)); let i = binary(L_DIVU, binary(L_SUB, target, form.base), const64(types[form.element].size)); let w = view_of(form.starts, node);
    jump_if(done, binary(L_LTU, i, if form.first { w.len } else { form.len }), false); set_slot(far, binary(L_SUB, add64(leaf(element(w, i), 0), tag_before(t)), here)); close_label(done);
    let d = get_slot(far); if size == 0 { append_number(out, binary(L_XOR, binary(L_SHL, d, const64(1)), binary(L_SHRS, d, const64(63))), 0, node); return; }
    if size < 8 { let bits = const64(64 - size * 8); check(binary(L_EQ, binary(L_SHRS, binary(L_SHL, d, bits), bits), d), line_of(node), WHY_FAR); } append_number(out, d, size, node);
}
// Writes the elements `w` of an array of `t`. Where all of them start is known after
// the first time, so what has distances is written twice.
fn write_elements(out: Val, w: View, t: i32, node: i64) {
    let outer = form; form = Form { base: w.base, len: w.len, element: t }; if !has_links(t) && !is_link(t) { write_each(out, w, t, node); form = outer; return; }
    form.starts = room_for(grow_of(TY_I64));
    for round in 2 {
        form.first = round == 0; set_length(out, const64(0)); let i = new_slot(TY_I64); set_slot(i, const64(0)); let end = open_label(O_BLOCK); forget_slot(i); let again = open_loop(); let at = get_slot(i); jump_if(end, binary(L_LTS, at, w.len), false);
        if form.first { append_word(form.starts, view_of(out, node).len, node); } write_form(out, element(w, at), t, node); set_slot(i, add64(at, 1)); close_loop(again); close_label(end);
    } form = outer;
}

// Leaves if fewer than `size` bytes follow.
fn need(cursor: i32, limit: i32, size: i32) { if !wired { jump_if(form.bad, binary(L_LTU, binary(L_SUB, limit, get_slot(cursor)), size), true); } }
fn skip(cursor: i32, size: i32) { set_slot(cursor, binary(L_ADD, get_slot(cursor), size)); }
fn read_number(cursor: i32, limit: i32, size: i64, node: i64) -> i32 {
    if size > 0 { need(cursor, limit, const64(size)); let t = sized(size); let x = widened(load(get_slot(cursor), 0, t, ALIAS_ANY), t, TY_I64); skip(cursor, const64(size)); return x; }
    let first = open_vals.len; open_vals.push(pair(slice_of(TY_U8, true), get_slot(cursor), binary(L_SUB, limit, get_slot(cursor)))); let n = leaf(call_named(intern("rt::number_size") as i32, first, node), 0); jump_if(form.bad, unary(L_EQZ, n), true);
    let x = leaf(call_named(intern("rt::read_number") as i32, first, node), 0); open_vals.resize(first); skip(cursor, n); return x;
}
fn unfolded(x: i32) -> i32 { return binary(L_XOR, binary(L_SHRU, x, const64(1)), binary(L_SUB, const64(0), binary(L_AND, x, const64(1)))); }
// Reads what write_form wrote. `cursor` is a variable with the address, `limit` is where
// the bytes end. Arrays in an element of `rows` are where that has room.
recursive fn read_form(place: Val, t: i32, cursor: i32, limit: i32, node: i64, rows: Val = Val {}) {
    let c = types[t]; if c.size == 0 && wired { return; } if is_hollow(t) { need(cursor, limit, const64(1)); skip(cursor, const64(1)); return; }
    if is_raw(t) {
        need(cursor, limit, const64(c.size)); copy_bytes(address_of(place), get_slot(cursor), const64(c.size)); skip(cursor, const64(c.size));
        if !wired && wants_look(t) { let image = Image { form.base, const64(0), form.element, form.bad }; look_at(place, image, node); } return;
    }
    if is_link(t) { read_distance(place, t, cursor, limit, node); return; }
    if c.class == C_PLAIN { store(place.a, place.offset, TY_I64, place.alias, unfolded(read_number(cursor, limit, 0, node))); return; }
    if c.class == C_STRUCT && !wired { let low = in_struct.len; pieces_of(t); for i in low..in_struct.len { let one = in_struct[i]; if one.field < 0 { need(cursor, limit, const64(one.size)); skip(cursor, const64(one.size)); } else { read_form(part(place, one.field, node), fields[one.field].type_id, cursor, limit, node, rows); } } in_struct.resize(low); return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { read_form(part(place, f, node), fields[f].type_id, cursor, limit, node, rows); } return; }
    if c.class == C_FIXED { read_each(view_of(place, node), c.a, cursor, limit, node, rows); return; }
    if c.class == C_ENUM {
        let size = if wired { -1 } else { form_size(t) }; var most = limit; if size >= 0 { need(cursor, limit, const64(size)); most = binary(L_ADD, get_slot(cursor), const64(size)); }
        let kind = tag_type(t); need(cursor, limit, const64(types[kind].size)); let tag = load(get_slot(cursor), 0, kind, ALIAS_ANY); skip(cursor, const64(types[kind].size)); if !wired { jump_if(form.bad, binary(I_LTU, tag, const32(c.field_count)), false); } set_tag(place, tag);
        for i in c.fields..c.fields + c.field_count { if variants[i].payload >= 0 {
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false); read_form(inside(place, variants[i].payload), variants[i].payload, cursor, most, node, rows); close_label(next);
        } } if size >= 0 { set_slot(cursor, most); } return;
    }
    let wide = if wired { 8 } else { 4 }; let with_room = c.class == C_GROW && c.count < 0; let most = if with_room { read_number(cursor, limit, wide, node) } else { const64(c.count) };
    let count = read_number(cursor, limit, prefix_size(t), node); var room = count; var end = limit;
    if c.class == C_LIMITED || with_room {
        room = most; if !wired { jump_if(form.bad, binary(L_LTU, most, count), true); let size = binary(L_MUL, most, const64(form_size(c.a))); need(cursor, limit, size); end = binary(L_ADD, get_slot(cursor), size); }
    } else if !wired { jump_if(form.bad, binary(L_LTU, binary(L_DIVU, binary(L_SUB, limit, get_slot(cursor)), const64(max(least_size(c.a), 1))), count), true); }
    let inner = rows.kind != V_NONE; if with_room { set_capacity(place, room); }
    let base = if inner && c.class == C_GROW { packed_room(rows, place, room, bytes_of_count(room, c.a), node) } else { view_of(place, node).base }; set_length(place, count); let bytes = bytes_of_count(count, c.a);
    let w = View { base, count, c.a, ALIAS_ELEMENT + plain_class(c.a) };
    if is_raw(c.a) && (wired || !wants_look(c.a)) { need(cursor, end, bytes); copy_bytes(base, get_slot(cursor), bytes); skip(cursor, bytes); }
    else { if !inner && c.class == C_GROW && is_packed(t) { unpack(place); } read_each(w, c.a, cursor, end, node, if inner || c.class != C_GROW { rows } else { place }); }
    if !wired && (c.class == C_LIMITED || with_room) { set_slot(cursor, end); }
}
recursive fn read_each(w: View, t: i32, cursor: i32, limit: i32, node: i64, rows: Val) {
    let i = new_slot(TY_I64); set_slot(i, const64(0)); let end = open_label(O_BLOCK); forget_slot(i); forget_slot(cursor); let again = open_loop();
    let at = get_slot(i); jump_if(end, binary(L_LTS, at, w.len), false); read_form(element(w, at), t, cursor, limit, node, rows); set_slot(i, add64(at, 1)); close_loop(again); close_label(end);
}
// The place of an element can be known later than the distance to it.
fn read_distance(place: Val, t: i32, cursor: i32, limit: i32, node: i64) {
    let c = types[t]; let here = get_slot(cursor); let size = link_size(t); let x = read_number(cursor, limit, size, node);
    let bits = const64(64 - size * 8); let far = if size == 0 { unfolded(x) } else if size < 8 { binary(L_SHRS, binary(L_SHL, x, bits), bits) } else { x };
    if !alike(c.a, form.element) && !is_variant_of(c.a, form.element) { node_error(node, "where the distances of such elements lead can't be known from bytes"); return; }
    var k = -1; for one, i in form_links { if one == t { k = i; } } if k < 0 { k = form_links.len; form_links.push(t); }
    let past = open_label(O_BLOCK); if c.optional { store(place.a, place.offset, sized(c.count), place.alias, widened(const64(0), TY_I64, sized(c.count))); jump_if(past, unary(L_EQZ, far), true); }
    append_word(form.holes, address_of(place), node); append_word(form.holes, binary(L_SUB, binary(L_ADD, here, far), form.from), node); append_word(form.holes, const64(k), node); close_label(past);
}
// Fills `out` with elements of `t` from the bytes between two addresses.
fn read_elements(out: Val, t: i32, from: i32, limit: i32, bad: i32, node: i64) {
    let outer = form; let held = form_links.len; let linked = has_links(t) || is_link(t); let w = view_of(out, node); form = Form { base: w.base, element: t, bad: bad, from: from };
    if linked { form.starts = room_for(grow_of(TY_I64)); form.holes = room_for(grow_of(TY_I64)); }
    let cursor = new_slot(TY_I64); set_slot(cursor, from); let i = new_slot(TY_I64); set_slot(i, const64(0)); let end = open_label(O_BLOCK); forget_slot(i); forget_slot(cursor); let again = open_loop();
    let at = get_slot(i); let now = get_slot(cursor); jump_if(end, binary(L_LTU, now, limit), false); let fits = binary(L_LTU, at, capacity_of(out)); if types[out.type_id].count > 0 { jump_if(bad, fits, false); } else { check(fits, line_of(node), why_full(out)); }
    if linked { append_word(form.starts, binary(L_SUB, now, from), node); } read_form(element(View { w.base, add64(at, 1), t, w.alias, w.from, w.beyond, w.how }, at), t, cursor, limit, node, if is_packed(out.type_id) { out } else { Val {} });
    jump_if(bad, binary(L_EQ, get_slot(cursor), now), true); set_slot(i, add64(at, 1)); close_loop(again); close_label(end); set_length(out, get_slot(i));
    if linked {
        let all = view_of(form.holes, node); let starts = view_of(form.starts, node); let h = new_slot(TY_I64); set_slot(h, const64(0)); let done = open_label(O_BLOCK); forget_slot(h); let next = open_loop(); let k = get_slot(h); jump_if(done, binary(L_LTS, k, all.len), false);
        let address = leaf(element(all, k), 0); let to = leaf(element(all, add64(k, 1)), 0); let which = leaf(element(all, add64(k, 2)), 0);
        for j in held..form_links.len {
            let l = form_links[j];
            let other = open_label(O_BLOCK); jump_if(other, binary(L_EQ, which, const64(j)), false); let first = open_vals.len; let before = tag_before(l);
            open_vals.push(pair(slice_of(TY_I64, true), starts.base, starts.len)); open_vals.push(value_of(TY_I64, add64(to, -before))); let n = leaf(call_named(intern("rt::find_start") as i32, first, node), 0); open_vals.resize(first); jump_if(bad, binary(L_LTS, n, const64(0)), true);
            let target = binary(L_ADD, w.base, bytes_of_count(n, t)); if before > 0 { let kind = tag_type(t); jump_if(bad, binary(I_EQ, load(target, 0, kind, ALIAS_ELEMENT + TY_U8), const32(types[types[l].a].count - 1)), false); }
            write_link(memory(l, address, 0, ALIAS_ANY), target, node); close_label(other);
        }
        set_slot(h, add64(k, 3)); close_loop(next); close_label(done);
    }
    form = outer; form_links.resize(held);
}
