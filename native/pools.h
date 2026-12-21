/* Reusable array companions share the owner's planned lifetime. */
static GRegion *g_pool_region(GRef header,int mode) {
    GArray value;memcpy(&value,g_address(header),sizeof value);
    if(!value.region || !value.region->freelist || value.region->free_mode!=mode)g_panic("pool has no receiving freelist");
    return value.region;
}
static void g_pool_init(GRef header,int64_t slot,int mode) {
    GArray value;memcpy(&value,g_address(header),sizeof value);
    if(!value.region)g_panic("pool has no receiving region");
    GRegion *free=g_region_slot(slot);
    if (free->pool_buffer) free->pool_buffer->entry=free->pool_buffer->used;
    value.region->freelist=free;value.region->free_count=0;value.region->free_mode=mode;
}
static GPoolBuffer *g_pool_require(GRegion *region,size_t extra) {
    GPoolBuffer *buffer=region->pool_buffer;
    if (!buffer) {
        buffer=calloc(1,sizeof *buffer);
        if (!buffer) g_panic("out of memory allocating pool freelist");
        buffer->next=g_pool_buffers;
        g_pool_buffers=region->pool_buffer=buffer;
    }
    if (extra <= buffer->capacity-buffer->used) return buffer;
    size_t limit=GS_STACK_RESERVE;
    if (extra > limit-buffer->used) g_panic("pool freelist region exhausted");
    size_t need=buffer->used+extra;
    size_t cap=buffer->capacity ? buffer->capacity : 64;
    while (cap < need) cap=cap > limit/2 ? limit : cap*2;
    /* Unused node fields are copied by pool images. calloc preserves the
       zero-filled initial image and lets large fresh pages fault on use. */
    unsigned char *data=calloc(1,cap);
    if (!data) g_panic("out of memory growing pool freelist");
    if (buffer->used) memcpy(data,buffer->data,buffer->used);
    free(buffer->data);
    buffer->capacity=cap;
    buffer->data=data;
    return buffer;
}

/* A new tree needs a header and a leaf. In an existing tree, insertion
   can split each level once and add a new root. */
static GPoolBuffer *g_pool_tree_require(GRegion *owner) {
    size_t extra=2*GS_SPAN_NODE;
    if (owner->free_count) {
        GPoolBuffer *buffer=owner->freelist->pool_buffer;
        extra=G_SPAN_HEADROOM(buffer->data+buffer->entry);
    }
    return g_pool_require(owner->freelist,extra);
}
static void g_pool_free_span(GRegion *owner,int64_t index,int64_t count) {
    GPoolBuffer *buffer=g_pool_tree_require(owner);
    unsigned char *top=buffer->data+buffer->used;
    gs_spans_free(buffer->data+buffer->entry,&owner->free_count,&top,index,count);
    buffer->used=(size_t)(top-buffer->data);
}
static int64_t g_pool_take(GRef header,int64_t width) {
    GRegion *owner=g_pool_region(header,1);GArray value;memcpy(&value,g_address(header),sizeof value);
    int64_t index=value.len;
    if(owner->free_count) {
        GPoolBuffer *buffer=owner->freelist->pool_buffer;
        owner->free_count--;
        buffer->used-=8;
        memcpy(&index,buffer->data+buffer->used,8);
    } else {
        if(index==INT64_MAX)g_panic("array length overflow");g_reserve(header,3,-1,0,width,index+1);
    }
    return index;
}
static void g_pool_commit(GRef header,int64_t index) {
    GArray value;memcpy(&value,g_address(header),sizeof value);
    if(index==value.len)g_set_len(header,3,-1,0,index+1);
}
static void g_pool_free(GRef header,int64_t index,const char *file,int line) {
    GRegion *owner=g_pool_region(header,1);GArray value;memcpy(&value,g_address(header),sizeof value);
    if(index<0 || index>=value.len)g_index_fail(index,value.len,file,line);
    GPoolBuffer *buffer=g_pool_require(owner->freelist,8);
    memcpy(buffer->data+buffer->used,&index,8);
    buffer->used+=8;
    owner->free_count++;
}
static int64_t g_pool_slice_index(GRef header,GSlice slice,int64_t width,const char *file,int line) {
    if(!slice.len)return 0;
    GArray value;memcpy(&value,g_address(header),sizeof value);
    uint64_t offset=(uint64_t)((uintptr_t)slice.base-(uintptr_t)value.data);
    if(slice.len<0 || offset%(uint64_t)width || offset/(uint64_t)width>=(uint64_t)value.len ||
       (uint64_t)slice.len>(uint64_t)value.len-offset/(uint64_t)width)gs_abort(GS_E_POOLSLICE,file,line);
    return (int64_t)(offset/(uint64_t)width);
}
static void g_pool_slice_free(GRef header,GSlice slice,int64_t width,const char *file,int line) {
    GRegion *owner=g_pool_region(header,2);int64_t index=g_pool_slice_index(header,slice,width,file,line);
    if(slice.len) g_pool_free_span(owner,index,slice.len);
}
static GSlice g_pool_slice_resize(GRef header,GSlice old,int64_t count,int64_t width,const char *file,int line) {
    GRegion *owner=g_pool_region(header,2);GRegion *free=owner->freelist;
    GArray value;memcpy(&value,g_address(header),sizeof value);
    if(count<0 || width<=0)gs_abort(GS_E_SLICELEN,file,line);
    if(!count && !old.len)return (GSlice){value.data?value.data:&g_empty_byte,0};
    if(value.data==&g_empty_byte || !owner->base) {
        g_array_place(header);memcpy(&value,g_address(header),sizeof value);
    }
    if((uint64_t)count>owner->usable/(uint64_t)width)gs_abort(GS_E_SLICELEN,file,line);
    int64_t index=g_pool_slice_index(header,old,width,file,line);
    if(count<=old.len) {
        if(count<old.len) {
            g_pool_free_span(owner,index+count,old.len-count);
        }
    } else {
        if(!old.len) {
            if(owner->free_count) {
                GPoolBuffer *buffer=free->pool_buffer;
                unsigned char *top=buffer->data+buffer->used;
                index=gs_spans_alloc(buffer->data+buffer->entry,&owner->free_count,&top,value.len,count);
            } else {
                index=value.len;
            }
        } else if(index+old.len!=value.len) {
            GPoolBuffer *buffer=g_pool_tree_require(owner);
            unsigned char *top=buffer->data+buffer->used;
            index=gs_spans_regrow(buffer->data+buffer->entry,&owner->free_count,&top,value.len,index,old.len,count);
            buffer->used=(size_t)(top-buffer->data);
        }
        if(index>INT64_MAX-count)g_panic("pool slice length overflow");
        int64_t end=index+count;g_reserve(header,3,-1,0,width,end);
        if(old.len)g_move_bytes(value.data+(size_t)index*(size_t)width,g_address(old.base),(size_t)old.len*(size_t)width);
        if(end>value.len)g_set_len(header,3,-1,0,end);
    }
    return (GSlice){g_moving(header,index*width),count};
}
static int64_t g_pool_image_size(GRef header) {
    GArray value;memcpy(&value,g_address(header),sizeof value);GRegion *owner=value.region;
    int64_t width=8;if(owner->free_mode==2)width=GS_SPAN_NODE;
    if(owner->free_count>(INT64_MAX-8)/width)g_panic("pool image size overflow");return 8+owner->free_count*width;
}
static uint8_t *g_pool_image_write(uint8_t *image,GRef header) {
    GArray value;memcpy(&value,g_address(header),sizeof value);GRegion *owner=value.region;
    int64_t bytes=g_pool_image_size(header)-8;memcpy(image,&owner->free_count,8);
    if(bytes) {
        GPoolBuffer *buffer=owner->freelist->pool_buffer;
        g_copy_bytes(image+8,buffer->data+buffer->entry,(size_t)bytes);
    }
    return image+8+bytes;
}
static const uint8_t *g_pool_image_read(GRef header,const uint8_t *image,int64_t slot,int mode) {
    g_pool_init(header,slot,mode);GRegion *owner=g_pool_region(header,mode);int64_t count;memcpy(&count,image,8);
    int64_t width=8;if(mode==2)width=GS_SPAN_NODE;
    if(count<0 || count>INT64_MAX/width)g_panic("invalid pool image length");int64_t bytes=count*width;
    if(bytes) {
        GPoolBuffer *buffer=g_pool_require(owner->freelist,(size_t)bytes);
        g_copy_bytes(buffer->data+buffer->entry,image+8,(size_t)bytes);
        buffer->used+=(size_t)bytes;
    }
    owner->free_count=count;return image+8+bytes;
}
