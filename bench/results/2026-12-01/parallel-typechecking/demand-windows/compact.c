static bool direct_compact_publication(void) {
    return direct_build_mode && getenv("GOOSE_NATIVE_DIRECT_COMPACT") &&
           getenv("GOOSE_NATIVE_DIRECT_INSTALL") && !getenv("GOOSE_NATIVE_DIRECT_INVENTORY");
}

static bool direct_omit_index(int table) {
    if (!direct_compact_publication() || !build_meta->root_action_record ||
        !build_meta->direct_call_record || build_meta->root_index_audit ||
        !getenv("GOOSE_NATIVE_DIRECT_LIST_AUDIT")) return false;
    switch (table) {
    case T_P_node_extra_slots: case T_P_node_extra_direct:
    case T_P_type_properties: case T_P_type_buckets: case T_P_type_links: case T_P_type_scan_marks:
    case T_P_enum_fixed_cache: case T_P_ident_table:
    case T_C_root_nodes: case T_C_root_symbols: case T_C_effect_lists: case T_C_effect_table:
    case T_C_name_table: case T_C_link_scopes: case T_C_name_hashes:
    case T_C_return_root_lists: case T_C_specialization_rows: case T_C_spec_hash_table:
        return true;
    default:
        return false;
    }
}
