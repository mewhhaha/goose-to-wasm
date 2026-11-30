/* Ordered relocation for the guarded Blot2 sibling witness. */
#include <stddef.h>

typedef struct {
    DeltaProgram *p;
    DeltaChecker *c;
    int64_t lengths[DELTA_TABLES];
    int64_t *type_map, *effect_map;
    int64_t final_types, final_effects, flow_offset;
} NativeMerge;

static int64_t read64(const void *p) { int64_t v; memcpy(&v,p,8); return v; }
static int32_t read32(const void *p) { int32_t v; memcpy(&v,p,4); return v; }
static void put64(void *p,int64_t v) { memcpy(p,&v,8); }
static void put32(void *p,int64_t v) { SPARSE_REQUIRE((int64_t)(int32_t)v==v); int32_t w=(int32_t)v; memcpy(p,&w,4); }
static int64_t base_len(size_t table) { return sparse_before[table].array.len; }
static int64_t work_len(size_t table) { return native_shared->tables[table].worker_len; }
static const uint8_t *work_appends(size_t table) {
    return native_shared->data + native_shared->tables[table].appended;
}
static int64_t rebase(const NativeMerge *m,size_t table,int64_t value) {
    if(value<base_len(table) || value>=work_len(table)) return value;
    if(table==T_P_types) return m->type_map[value-base_len(table)];
    if(table==T_C_effects) return m->effect_map[value-base_len(table)];
    return value + m->lengths[table] - base_len(table);
}
static void bind64(NativeMerge *m,uint8_t *r,size_t at,size_t table) {
    put64(r+at,rebase(m,table,read64(r+at)));
}
static void bind32(NativeMerge *m,uint8_t *r,size_t at,size_t table) {
    put32(r+at,rebase(m,table,read32(r+at)));
}
static uint8_t *set_rows(NativeMerge *m,size_t table,int64_t width,int64_t count) {
    GRef ref=delta_ref(m->p,m->c,table);
    if(count>0) g_reserve(ref,3,-1,0,width,count);
    g_set_len(ref,3,-1,0,count);
    return sparse_array(m->p,m->c,table).data;
}

static int const_slice(const uint8_t *r) {
    int64_t element=read64(r+8);
    return read64(r)==6 && read64(r+40)==4 && element>=0 && element<base_len(T_P_types) &&
        read64(r+24)<0 && read64(r+32)<0 && read64(r+48)<0 && read64(r+104)<0 &&
        read64(r+112)<0 && read64(r+128)<0 && read64(r+136)<0;
}
static void merge_maps(NativeMerge *m) {
    GArray types=sparse_array(m->p,m->c,T_P_types);
    const uint8_t *added=work_appends(T_P_types);
    SPARSE_REQUIRE(types.region->width==173 && work_len(T_P_types)>=base_len(T_P_types));
    m->type_map=malloc((size_t)(work_len(T_P_types)-base_len(T_P_types))*sizeof *m->type_map);
    SPARSE_REQUIRE(m->type_map);
    int64_t next=types.len, aliases=0;
    for(int64_t i=0;i<work_len(T_P_types)-base_len(T_P_types);i++) {
        const uint8_t *row=added+(size_t)i*173;
        int64_t installed=-1;
        if(const_slice(row)) {
            for(int64_t j=base_len(T_P_types);j<types.len;j++)
                if(!memcmp(row,types.data+(size_t)j*173,173)) {installed=j;break;}
        }
        if(installed>=0) aliases++;
        else installed=next++;
        m->type_map[i]=installed;
    }
    m->final_types=next;
    native_shared->aliases=aliases;

    GArray effects=sparse_array(m->p,m->c,T_C_effects);
    SPARSE_REQUIRE(effects.region->width==32 && work_len(T_C_effects)>=base_len(T_C_effects));
    m->effect_map=malloc((size_t)(work_len(T_C_effects)-base_len(T_C_effects))*sizeof *m->effect_map);
    SPARSE_REQUIRE(m->effect_map);
    int64_t dependency=native_shared->edge[1];
    GArray lists=sparse_array(m->p,m->c,T_C_effect_lists);
    SPARSE_REQUIRE(dependency>=0 && dependency<lists.len && lists.region->width==20);
    int64_t effect=read64(lists.data+(size_t)dependency*20);
    next=effects.len;
    added=work_appends(T_C_effects);
    int64_t shared=0;
    for(int64_t i=0;i<work_len(T_C_effects)-base_len(T_C_effects);i++) {
        const uint8_t *row=added+(size_t)i*32;
        if(read64(row)==dependency) {
            SPARSE_REQUIRE(effect>=base_len(T_C_effects) && effect<effects.len);
            const uint8_t *existing=effects.data+(size_t)effect*32;
            SPARSE_REQUIRE(!memcmp(row,existing,24));
            m->effect_map[i]=effect;
            effect=read64(existing+24);
            shared++;
        } else m->effect_map[i]=next++;
    }
    SPARSE_REQUIRE(effect==-1 && shared==peer_exchange->applied);
    m->final_effects=next;
    native_shared->shared_effects=shared;
}

static void relocate_row(NativeMerge *m,size_t table,uint8_t *r) {
#define R(off,t) bind64(m,r,off,t)
#define I(off,t) bind32(m,r,off,t)
    switch(table) {
    case T_P_nodes: case T_C_syntax_nodes: {
        I(20,T_P_tokens);
        for(int off=24;off<=44;off+=4) I(off,T_P_nodes);
        I(48,T_P_types);
        I(52,T_P_nodes); I(52,T_P_symbols);
        I(56,T_C_scopes);
        int kind=read32(r+16);
        if(kind==18 || kind==19 || kind==30 || kind==32 || kind==43) I(60,T_P_types);
        I(60,T_P_nodes);
        break;
    }
    case T_P_types: {
        R(8,T_P_types); R(112,T_P_types);
        R(24,T_P_nodes); R(32,T_P_nodes); R(128,T_P_nodes); R(136,T_P_nodes);
        R(48,T_P_tokens);
        int64_t kind=read64(r);
        bind64(m,r,104,(kind==8 || kind==9)?T_P_types:T_P_symbols);
        break;
    }
    case T_P_symbols:
        R(0,T_P_tokens); R(8,T_P_types); R(16,T_P_nodes); R(24,T_C_scopes);
        R(48,T_P_symbols); R(56,T_P_nodes); R(80,T_P_symbols);
        R(88,T_P_symbols); R(96,T_P_symbols); R(104,T_P_nodes);
        break;
    case T_P_node_extras: {
        int32_t key=read32(r);
        if(key<=-2) put32(r,-2-rebase(m,T_P_nodes,-2-(int64_t)key));
        I(0,T_P_nodes); I(4,T_P_nodes); I(8,T_P_nodes); I(12,T_P_nodes);
        I(16,T_P_types); I(20,T_P_nodes);
        break;
    }
    case T_C_scopes:
        R(0,T_C_scopes); R(8,T_P_nodes); R(24,T_P_nodes); R(32,T_C_scopes);
        R(40,T_C_variables); R(48,T_C_outer_exits);
        for(int off=62;off<78;off+=4) I(off,T_P_symbols);
        break;
    case T_C_variables:
        R(0,T_P_symbols); R(12,T_P_types); R(20,T_C_variables);
        R(28,T_P_tokens); R(36,T_P_tokens); R(44,T_P_symbols); R(52,T_P_tokens);
        for(int off=60;off<=68;off+=8) {
            int64_t value=read64(r+off);
            if(value>sparse_c.C_flow_clock) put64(r+off,value+m->flow_offset);
        }
        break;
    case T_C_specializations:
        R(0,T_P_nodes); R(8,T_P_symbols); R(16,T_C_bindings);
        R(40,T_C_specializations); R(48,T_C_specializations);
        break;
    case T_C_bindings:
        R(0,T_P_nodes); R(8,T_P_types); R(16,T_C_binding_work);
        break;
    case T_C_roots: {
        int64_t value=read32(r);
        if(value<=-10) put32(r,-10-rebase(m,T_P_symbols,-10-value));
        I(0,T_P_nodes); I(4,T_P_symbols); I(12,T_C_roots);
        break;
    }
    case T_C_return_roots:
        R(0,T_P_nodes); R(16,T_P_symbols); R(32,T_C_return_roots);
        break;
    case T_C_effects:
        R(0,T_P_nodes); R(8,T_P_symbols); R(24,T_C_effects);
        break;
    case T_C_need_frames:
        R(0,T_P_nodes); R(8,T_C_need_frames);
        break;
    case T_C_need_edges:
        R(0,T_P_nodes); R(8,T_P_tokens); R(16,T_C_need_frames);
        break;
    case T_C_variable_lookup: R(0,T_C_variables);break;
    case T_C_root_nodes: case T_C_root_symbols: I(0,T_C_roots);break;
    case T_C_syntax_lookup: I(0,T_C_syntax_nodes);break;
    case T_C_reparse_body_tok: I(0,T_P_tokens);break;
    case T_C_node_nonnegative: R(0,T_P_symbols);break;
    case T_C_environment_heads: R(0,T_C_environments);break;
    case T_C_effect_lists: R(0,T_C_effects);R(8,T_C_effects);break;
    case T_C_return_root_lists: R(0,T_C_return_roots);R(8,T_C_return_roots);break;
    case T_C_specialization_rows: R(0,T_C_specializations);R(8,T_C_specializations);break;
    default: abort();
    }
#undef R
#undef I
}

static size_t field_width(size_t table,size_t at,size_t width) {
    switch(table) {
    case T_P_nodes: case T_C_syntax_nodes: return at<16?8:4;
    case T_P_types: return at<144?8:at==144?1:(at==145 || at==161)?8:4;
    case T_P_node_extras: return at<24?4:8;
    case T_C_scopes: return at<56?8:(at==60 || at==61)?1:4;
    case T_C_variables: return at>=8 && at<12?1:8;
    case T_C_roots: return 4;
    case T_C_bindings: return at<24?8:1;
    case T_C_effect_lists: case T_C_return_root_lists: return at<16?8:4;
    default: return width==4?4:8;
    }
}
static int index_space(size_t table) {
    switch(table) {
    case T_C_variable_lookup: case T_C_root_symbols: return T_P_symbols;
    case T_C_root_nodes: case T_C_syntax_lookup: case T_C_reparse_body_tok:
    case T_C_node_nonnegative: case T_C_environment_heads: case T_C_effect_lists:
    case T_C_return_root_lists: case T_C_specialization_rows: return T_P_nodes;
    default: return -1;
    }
}
static int64_t row_slot(NativeMerge *m,size_t table,int64_t worker) {
    int space=index_space(table);
    if(space>=0) return worker>=base_len(space)?worker+m->lengths[space]-base_len(space):worker;
    if(table==T_C_need_edges && worker>=native_shared->edge[0])
        return rebase(m,table,worker)+1;
    return rebase(m,table,worker);
}
static void default_row(size_t table,uint8_t *out,size_t width) {
    memset(out,0xff,width);
    if(table==T_C_node_nonnegative) put64(out,-2);
    if(table==T_C_effect_lists || table==T_C_return_root_lists) put32(out+16,0);
}
static void merge_row_table(NativeMerge *m,size_t table) {
    const SparseDiff *d=&native_shared->tables[table];
    int64_t before=m->lengths[table], first=base_len(table), count=work_len(table);
    if(!d->count && count==first && table!=T_C_need_edges) return;
    SPARSE_REQUIRE(count>=first && d->width>0 && d->width<=SPARSE_WIDTH);
    size_t width=(size_t)d->width;
    int indexed=index_space(table)>=0;
    int64_t final=before+count-first;
    if(indexed) {
        final=row_slot(m,table,count-1)+1;
        if(final<before) final=before;
    }
    if(table==T_P_types) final=m->final_types;
    if(table==T_C_effects) final=m->final_effects;
    if(table==T_C_need_edges) final++;
    uint8_t *data=set_rows(m,table,d->width,final);
    uint8_t empty[SPARSE_WIDTH], changed[SPARSE_WIDTH];
    if(indexed) {
        default_row(table,empty,width);
        for(int64_t i=before;i<final;i++) memcpy(data+(size_t)i*width,empty,width);
    }
    const uint8_t *log=native_shared->data+d->mutations;
    for(int64_t i=0;i<d->count;i++,log+=4+2*width) {
        uint32_t index;memcpy(&index,log,4);
        int64_t slot=row_slot(m,table,index);
        SPARSE_REQUIRE(index<(uint64_t)first && slot>=0 && slot<final);
        const uint8_t *old=log+4,*worker=old+width;
        uint8_t *out=data+(size_t)slot*width;
        memcpy(changed,worker,width);
        relocate_row(m,table,changed);
        for(size_t at=0;at<width;) {
            size_t field=field_width(table,at,width);
            SPARSE_REQUIRE(at+field<=width);
            if(memcmp(old+at,worker+at,field)) {
                if(memcmp(out+at,old+at,field) && memcmp(out+at,changed+at,field)) {
                    fprintf(stderr,"NATIVE_CONFLICT %zu %" PRIu32 " %zu\n",table,index,at);
                    abort();
                }
                memcpy(out+at,changed+at,field);
            }
            at+=field;
        }
    }
    const uint8_t *append=work_appends(table);
    for(int64_t i=first;i<count;i++,append+=width) {
        int64_t slot=row_slot(m,table,i);
        SPARSE_REQUIRE(slot>=0 && slot<final);
        if(indexed && memcmp(append,empty,width)==0) continue;
        memcpy(changed,append,width);
        relocate_row(m,table,changed);
        uint8_t *out=data+(size_t)slot*width;
        if(!indexed && slot<before) {
            SPARSE_REQUIRE((table==T_P_types || table==T_C_effects) && !memcmp(out,changed,width));
        } else memcpy(out,changed,width);
    }
    if(table==T_C_need_edges) {
        SPARSE_REQUIRE(!m->lengths[T_C_needs]);
        int64_t position=row_slot(m,table,native_shared->edge[0])-1;
        SPARSE_REQUIRE(position>=before && position<final);
        int64_t edge[3]={native_shared->edge[1],native_shared->edge[2],native_shared->edge[3]};
        relocate_row(m,table,(uint8_t *)edge);
        memcpy(data+(size_t)position*width,edge,sizeof edge);
    }
}

static void merge_extras(NativeMerge *m) {
    GArray extras=sparse_array(m->p,m->c,T_P_node_extras);
    GArray direct=sparse_array(m->p,m->c,T_P_node_extra_direct);
    int64_t negative=m->p->P_node_extra_neg;
    SPARSE_REQUIRE(!native_shared->tables[T_P_node_extras].count);
    for(int64_t i=m->lengths[T_P_node_extras];i<extras.len;i++) {
        int32_t key=read32(extras.data+(size_t)i*32);
        if(key>=0) {
            SPARSE_REQUIRE(key<direct.len && !read32(direct.data+(size_t)key*4));
            put32(direct.data+(size_t)key*4,i+1);
        } else negative++;
    }
    int64_t cap=m->lengths[T_P_node_extra_slots];
    while((negative-1)*2>=cap) cap=cap>0?cap*2:32;
    uint8_t *slots=set_rows(m,T_P_node_extra_slots,4,cap);
    memset(slots,0,(size_t)cap*4);
    for(int64_t i=0;i<extras.len;i++) {
        int64_t key=read32(extras.data+(size_t)i*32);
        if(key>=0) continue;
        uint64_t h=(uint64_t)key*UINT64_C(11400714819323198485);
        size_t slot=(size_t)((h^(h>>32))&(uint64_t)(cap-1));
        while(read32(slots+slot*4)) slot=(slot+1)&(size_t)(cap-1);
        put32(slots+slot*4,i+1);
    }
    m->p->P_node_extra_neg=negative;
}

static uint64_t mix_type(uint64_t h,int64_t word) {
    h=(h^(uint64_t)word)*UINT64_C(1099511628211);
    return h^(h>>29);
}
static void merge_type_index(NativeMerge *m) {
    GArray types=sparse_array(m->p,m->c,T_P_types);
    int64_t count=rebase(m,T_P_types,native_shared->p.P_type_indexed-1)+1;
    SPARSE_REQUIRE(count>0 && count<=types.len);
    m->p->P_type_indexed=count;
    int64_t cap=m->lengths[T_P_type_buckets];
    while(count>cap) cap*=2;
    uint8_t *buckets=set_rows(m,T_P_type_buckets,16,cap);
    uint8_t *links=set_rows(m,T_P_type_links,16,count);
    memset(buckets,0xff,(size_t)cap*16);
    for(int64_t i=0;i<count;i++) {
        const uint8_t *row=types.data+(size_t)i*173;
        int64_t kind=read64(row);
        uint64_t h=mix_type(UINT64_C(1469598103934665603),kind);
        h=mix_type(h,read64(row+8));
        h=mix_type(h,read64(row+16));
        h=mix_type(h,read64(row+40));
        h=mix_type(h,kind==5?-1:read64(row+24))>>1;
        uint8_t *bucket=buckets+(h&(uint64_t)(cap-1))*16;
        int64_t tail=read64(bucket+8);
        if(tail>=0) put64(links+(size_t)tail*16,i);
        else put64(bucket,i);
        put64(bucket+8,i);
        put64(links+(size_t)i*16,-1);
        put64(links+(size_t)i*16+8,(int64_t)h);
    }
}
static void merge_spec_index(NativeMerge *m) {
    GArray specs=sparse_array(m->p,m->c,T_C_specializations);
    int64_t cap=m->lengths[T_C_spec_hash_table];
    while(cap<=2*specs.len) cap*=2;
    uint8_t *slots=set_rows(m,T_C_spec_hash_table,4,cap);
    memset(slots,0xff,(size_t)cap*4);
    for(int64_t i=0;i<specs.len;i++) {
        uint8_t *row=specs.data+(size_t)i*56;
        size_t slot=(uint64_t)read64(row+32)&(uint64_t)(cap-1);
        put64(row+48,read32(slots+slot*4));
        put32(slots+slot*4,i);
    }
}
static void merge_effect_index(NativeMerge *m) {
    GArray effects=sparse_array(m->p,m->c,T_C_effects);
    GArray lists=sparse_array(m->p,m->c,T_C_effect_lists);
    GArray active=sparse_array(m->p,m->c,T_C_checking);
    GArray nodes=sparse_array(m->p,m->c,T_P_nodes);
    int64_t used=0,cap=m->lengths[T_C_effect_table], count=m->c->C_checking_count;
    SPARSE_REQUIRE(count<=active.len);
    int64_t frames[128];
    SPARSE_REQUIRE(count<=128);
    for(int64_t i=0;i<count;i++) frames[i]=read64(active.data+(size_t)i*(size_t)active.region->width);
    for(int64_t i=0;i<count;i++) {
        int64_t fn=frames[i];
        for(int64_t j=0;j<i;j++) if(frames[j]==fn) {fn=-1;break;}
        if(fn<0 || fn>=lists.len || (read64(nodes.data+(size_t)fn*64+8)&256)) {frames[i]=-1;continue;}
        int64_t size=read32(lists.data+(size_t)fn*20+16);
        if(size<=16) {frames[i]=-1;continue;}
        used+=size;
    }
    while(cap<=(used+1)*2) cap*=2;
    uint8_t *slots=set_rows(m,T_C_effect_table,8,cap);
    memset(slots,0,(size_t)cap*8);
    for(int64_t i=0;i<count;i++) {
        int64_t fn=frames[i];
        if(fn<0) continue;
        for(int64_t row=read64(lists.data+(size_t)fn*20);row>=0;) {
            SPARSE_REQUIRE(row<effects.len);
            const uint8_t *v=effects.data+(size_t)row*32;
            uint64_t key=((uint64_t)fn<<34)|((uint64_t)read64(v+8)<<4)|(uint64_t)(read64(v+16)+1);
            uint64_t h=key*UINT64_C(11400714819323198485);
            size_t at=(h^(h>>31))&(uint64_t)(cap-1);
            while(read64(slots+at*8)) at=(at+1)&(size_t)(cap-1);
            put64(slots+at*8,(int64_t)key);
            row=read64(v+24);
        }
    }
    m->c->C_effect_table_used=used;
}

static void native_verify_scalars(void) {
    DeltaProgram old_p=sparse_p, new_p=native_shared->p;
    DeltaChecker old_c=sparse_c, new_c=native_shared->c;
#define SAME(record,field) new_##record.field=old_##record.field
    SAME(p,P_node_extra_neg);SAME(p,P_type_indexed);SAME(p,P_type_scan_stamp);
    SAME(c,C_effect_table_used);SAME(c,C_flow_clock);
    SAME(c,C_list_first);SAME(c,C_list_item);SAME(c,C_list_index);
    SAME(c,C_list_other_first);SAME(c,C_list_other_item);SAME(c,C_list_other_index);
    SAME(c,C_eff_fn0);SAME(c,C_eff_fn1);SAME(c,C_eff_kind0);SAME(c,C_eff_kind1);
    SAME(c,C_eff_root0);SAME(c,C_eff_root1);
#undef SAME
    SPARSE_REQUIRE(!memcmp(&old_p,&new_p,sizeof old_p) && !memcmp(&old_c,&new_c,sizeof old_c));
}
static void native_publish(GRef program,GRef checker) {
    uint64_t start=delta_ns();
    SPARSE_REQUIRE(peer_exchange && peer_exchange->applied>0 && !peer_exchange->early.reason &&
                   native_shared->edge[0]>=base_len(T_C_need_edges) &&
                   native_shared->edge[0]<=work_len(T_C_need_edges));
    native_verify_scalars();
    NativeMerge m={.p=(DeltaProgram *)g_address(program),.c=(DeltaChecker *)g_address(checker)};
    m.flow_offset=m.c->C_flow_clock-sparse_c.C_flow_clock;
    for(size_t i=0;i<DELTA_TABLES;i++) m.lengths[i]=sparse_array(m.p,m.c,i).len;
    merge_maps(&m);
    for(size_t i=0;i<DELTA_TABLES;i++) if(sparse_policy[i]==SPARSE_ROWS) merge_row_table(&m,i);
    uint64_t rows=delta_ns();
    merge_extras(&m); merge_type_index(&m); merge_spec_index(&m); merge_effect_index(&m);
    uint64_t indexed=delta_ns();
    set_rows(&m,T_P_type_properties,1,0);
    set_rows(&m,T_P_type_scan_marks,8,0);
    set_rows(&m,T_P_enum_fixed_cache,1,0);
    m.p->P_type_scan_stamp=0;
    m.c->C_list_first=-1; m.c->C_list_other_first=-1;
    m.c->C_eff_fn0=-1; m.c->C_eff_fn1=-1;
    m.c->C_flow_clock=native_shared->c.C_flow_clock+m.flow_offset;
    free(m.type_map); free(m.effect_map);
    fprintf(stderr,"NATIVE_PUBLICATION %zu %zu %zu %zu %" PRId64 " %" PRId64
            " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            native_shared->bytes,native_shared->dirty_pages,native_shared->faults,native_shared->changed_rows,
            native_shared->aliases,native_shared->shared_effects,
            native_shared->protection_start-native_shared->launch,
            native_shared->work_start-native_shared->protection_start,
            native_shared->work_end-native_shared->work_start,
            native_shared->pack_end-native_shared->work_end,
            start-native_shared->demand,rows-start,indexed-rows,start-native_shared->pack_end);
}
