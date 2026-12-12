// Special compiler used only to build the two benchmark guests. No nested
// references, slices, spare capacity, variable element widths or queue values.
fn cg_table_argument(p: Program&, m: CgModule&, id: i64) -> bool {
    if !m.regions_enabled || !p.wide || !cg_owner(p, id) || p.types[id].array_kind != A_GROW { return false; }
    let elem = p.types[id].element;
    return cg_wire_is_flat_fixed(p, elem) && !cg_encoded_scalar(p, elem);
}

fn cg_table_send(p: Program&, m: CgModule&, f: CgBody&, id: i64, val: i64, cursor: i64, node: i64) {
    cg_get(f, val); cg_pack_view(p, m, f, id, node); let view = cg_save(f, ws());
    cg_get(f, view); ws_ptr(f.code); cg_resolve_pointer(m, f); let base = cg_save(f, wa());
    cg_get(f, view); ws_count(f.code); let count = cg_save(f, 0x7e);
    cg_get(f, cursor); cg_get(f, count); wb_mem(f.code, 0x37, 0, 0);
    cg_get(f, cursor); cg_get(f, base); wb_i64(f.code, 4095); wb_byte(f.code, 0x83);
    wb_mem(f.code, 0x37, 0, 8); cg_wire_advance(f, cursor, 16);
    let stride = cg_size(p, p.types[id].element);
    cg_get(f, count); wb_i64(f.code, 2147483647 / stride); wb_byte(f.code, 0x56);
    cg_trap_if(p, m, f, node, "table too large");
    wb_i32(f.code, -2); cg_get(f, base);
    cg_get(f, count); wb_i64(f.code, stride); wb_byte(f.code, 0x7e); wb_byte(f.code, 0xa7);
    wb_i32(f.code, 0); wb_op(f.code, 0x10, m.imp_thread_spawn); wb_byte(f.code, 0x1a);
}

fn cg_table_receive(p: Program&, m: CgModule&, f: CgBody&, id: i64, dst: i64, cursor: i64, node: i64) {
    cg_get(f, cursor); wa_load(f.code, 0); let count = cg_save(f, wa());
    cg_get(f, cursor); wa_load(f.code, 8); let offset = cg_save(f, wa());
    cg_wire_advance(f, cursor, 16);
    let saved_node = f.active_node; let saved_dest = f.active_destination;
    let tdest = f.construction_destinations.len;
    f.construction_destinations.push(CgDestination { type_id: id, header: dst, lifetime: CG_EXISTING });
    f.active_node = node; f.active_destination = tdest;
    // Keep source and destination page offsets equal, leaving the ordinary
    // region limit and growable owner header entirely local.
    let base = cg_region_cursor(f, dst);
    cg_get(f, offset); cg_get(f, base); wa_op(f.code, 0x6b);
    wb_i64(f.code, 4095); wb_byte(f.code, 0x83);
    let padding = cg_save(f, wa());
    let top = cg_region_reserve(p, m, f, dst, padding, node);
    cg_region_publish(f, dst, top);
    let buf = cg_region_owner_image(p, m, f, id, dst, count, count, node);
    f.active_node = saved_node; f.active_destination = saved_dest;
    cg_get(f, count); wa_const(f.code, cg_size(p, p.types[id].element)); wa_op(f.code, 0x6c);
    let bytes = cg_save(f, wa());
    wb_i32(f.code, -1); cg_get(f, buf); cg_get(f, bytes); wb_byte(f.code, 0xa7);
    wb_i32(f.code, 0); wb_op(f.code, 0x10, m.imp_thread_spawn); wb_byte(f.code, 0x1a);
    cg_get(f, buf); cg_get(f, bytes); wa_op(f.code, 0x6a);
    let end = cg_save(f, wa()); cg_region_publish(f, dst, end);
}
