/* Native frame adapters over the pinned plain-C Goose region runtime.
   Cold, OS, and slow-path implementations live in storage_runtime.h (compiled
   once into G_RUNTIME_UNIT for split/separate builds, or static in single-TU). */
#if !defined(__OPTIMIZE__) && defined(GS_INLINE)
#undef GS_INLINE
#define GS_INLINE inline
#endif
#if defined(__clang__)
#define GS_COLD_INIT __attribute__((cold, optnone))
#elif defined(__GNUC__) && !defined(__TINYC__)
#define GS_COLD_INIT __attribute__((cold, optimize("O0")))
#else
#define GS_COLD_INIT
#endif
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <setjmp.h>
#ifdef GS_DEBUG
#include <inttypes.h>
#endif
#ifdef _WIN32
#define flockfile(f) _lock_file(f)
#define funlockfile(f) _unlock_file(f)
#ifdef GS_NEED_DLOPEN
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif
#else
#ifdef GS_NEED_DLOPEN
#include <dlfcn.h>
#endif
#endif
/* GCC 16.2 propagates an incorrect known-bit mask through specialised
   integer min/max calls (the stdlib exact formatting precision becomes zero). */
#if defined(__GNUC__) && !defined(__clang__) && __GNUC__ == 16 && __GNUC_MINOR__ == 2
#pragma GCC optimize ("no-ipa-bit-cp")
#endif

/* Mutable native state is G_SHARED (units.h): this unit's own in a single
   unit, defined by unit 0 and declared by the others in a split program. */
#ifndef G_SHARED
#define G_SPLIT 0
#define G_SHARED static
#define G_INIT(value) =value
#endif
#if G_SPLIT
/* runtime.h's instance globals pointer is static: every unit uses one. */
#define gs_gl g_instance_globals
G_SHARED GS_TLS void *gs_gl;
#endif
#ifdef GS_SEPARATE_RUNTIME
/* What the runtime body keeps to itself, from the runtime unit (runtime_unit.h). */
GS_API size_t g_runtime_region_usable(void);
GS_API long g_runtime_region_count(void);
GS_API size_t g_runtime_span_headroom(const uint8_t *base);
GS_API int g_runtime_float_digits(uint64_t f,int e,int bits,int emin,char *dig,int *k);
#define gs_float_digits g_runtime_float_digits
GS_API uint8_t gs_trim_memory(void);
#define G_REGION_USABLE() g_runtime_region_usable()
#define G_REGION_COUNT() g_runtime_region_count()
#define G_SPAN_HEADROOM(base) g_runtime_span_headroom(base)
#else
#define G_REGION_USABLE() (gs_regions[gs_nregions-1].usable)
#define G_REGION_COUNT() gs_nregions
#define G_SPAN_HEADROOM(base) (((size_t)((const gs_sphead *)(base))->height+2)*GS_SPAN_NODE)
#endif

#ifndef G_STORAGE_CORE_TYPES
#define G_STORAGE_CORE_TYPES 1
typedef unsigned char *GRef;
typedef struct GRegion { gs_stack stack; unsigned char *base; size_t usable; int64_t capacity, width; unsigned char *entry; uint64_t keep_gen; uint64_t high_water; struct GRegion *freelist; int64_t free_count,free_mode; struct GPoolBuffer *pool_buffer; } GRegion;
typedef struct { GRef base; int64_t len; } GSlice;
typedef struct { unsigned char *data; int64_t len; GRegion *region; } GArray;
typedef struct GPublication { struct GPublication *parent;GRef source,target; } GPublication;
#endif

/* Only the runtime can reference freelist bytes. Watermarks store offsets
   so growing an inner pool preserves the outer pool across relocation. */
typedef struct GPoolBuffer {
    struct GPoolBuffer *next;
    unsigned char *data;
    size_t entry, used, capacity;
} GPoolBuffer;

#ifdef G_NO_POOLS
typedef struct { unsigned char *top; int64_t capacity, width; unsigned char *entry; } GWatermark;
#else
typedef struct { unsigned char *top; int64_t capacity, width; unsigned char *entry; GRegion *freelist; int64_t free_count,free_mode; size_t pool_entry,pool_used; } GWatermark;
#endif
typedef struct { unsigned char *data,*previous; } GFixed;
typedef struct GClosure { void *function; int64_t count; GRef captures[]; } GClosure;
typedef struct GAllocation { struct GAllocation *next; void *data; } GAllocation;

G_SHARED GS_TLS GRegion *g_regions;
G_SHARED GS_TLS int64_t g_region_count, g_region_peak;
G_SHARED GS_TLS GRegion g_fixed_region;
G_SHARED GS_TLS GAllocation *g_allocations;
G_SHARED GS_TLS GPoolBuffer *g_pool_buffers;
G_SHARED GS_TLS uint64_t g_legacy_bytes;
G_SHARED GS_TLS uintptr_t g_native_stack_low;
G_SHARED GS_TLS uintptr_t g_native_stack_guard G_INIT(~(uintptr_t)0);
G_SHARED GS_TLS GPublication *g_publication_top;
G_SHARED GS_TLS int64_t g_region_base;
G_SHARED GS_TLS uint64_t g_keep_gen, g_keep_seq;
G_SHARED GS_TLS int g_in_goose;
G_SHARED int g_runtime_active;

#ifdef GS_SEPARATE_RUNTIME
extern int g_argc;
extern char **g_argv;
extern unsigned char g_empty_byte;
#else
static int g_argc;
static char **g_argv;
static unsigned char g_empty_byte;
#endif

/* Declarations of cold, OS, and slow-path functions defined in storage_runtime.h. */
GS_API void g_raise_main_stack(void);
GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_panic(const char *message);
GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_panic_at(const char *message,const char *file,int line);
GS_API GS_NOINLINE __attribute__((cold)) uintptr_t g_stack_check_low(void);
GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_index_fail(int64_t index,int64_t length,const char *file,int line);
GS_API void *g_private_alloc(size_t count, size_t width);
GS_API void g_private_free(void *p);
GS_API GS_NOINLINE void g_region_map(GRegion *region);
GS_API GS_NOINLINE __attribute__((cold)) void g_header_changed_slow(GRef address, GPublication *top);
GS_API GS_NOINLINE void g_array_place_impl(GRef r, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) void g_reserve_outside(GRef r,int64_t width,int64_t count, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) GRef g_push_slot_slow(GRef r,int kind,int64_t fixed,int prefix,int64_t width, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) GRef g_push_slow(GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) void g_append_fixed_slow(GRef dst,int kind,int64_t fixed,int prefix,int64_t width,GRef src,int skind,int64_t sfixed,int sprefix, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) void g_append_slice_slow(GRef dst,int kind,int64_t width,GSlice src, GPublication *top);
GS_API void g_append_bytes_impl(GRef r,int kind,int64_t fixed,int prefix,const void *data,int64_t count, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) void g_bytes_slow(GArray *out,const void *p,int64_t n, GPublication *top);
GS_API double g_mul_add(double x,double y,double z);
GS_API float g_mul_addf(float x,float y,float z);
GS_API int64_t g_find_any(GSlice s,GRef set);
GS_API int64_t g_find_pair(GSlice s,GRef a,int64_t d,GRef b);
GS_API uint64_t g_float_wrap(double a);
GS_API int64_t g_f64_digits(double x,GSlice out,GRef point);
GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_debug_fail(const char *file,int line,const char *format,...);
GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_abort_value(GArray message,const char *file,int line);
GS_API int g_os_read_file(GSlice path,GRef out);
GS_API int g_os_write_mode(GSlice path,GSlice data,const char *mode);
GS_API int g_os_write_atomic(GSlice path,GSlice data);
GS_API int g_os_kind(GSlice path);
GS_API int g_os_line(GRef out);
GS_API void g_os_stdin(GRef out);
GS_API void g_os_arg(int64_t i,GRef out);
GS_API int g_os_env(GSlice name,GRef out);
GS_API int64_t g_os_time(int monotonic);
GS_API void g_os_sleep(int64_t ms);
GS_API uint64_t g_os_random(void);
GS_API int g_os_list(GSlice path,GRef out);
GS_API int g_os_read_stdin_max(GRef out,int64_t max);
GS_API int g_os_random_bytes(GSlice out);
GS_API int g_os_path_op(GSlice path,int op);
GS_API int g_os_rename(GSlice from,GSlice to);
GS_API int64_t g_os_realpath(GSlice path,GSlice out);
GS_API int g_os_resource(GRef out);
GS_API int64_t g_os_read_file_range(GSlice path,int64_t offset,int64_t limit,GRef out);

#if defined(__linux__) && defined(__x86_64__) && !defined(__TINYC__) && defined(__has_builtin)
#if __has_builtin(__builtin_stack_address)
#define GS_NATIVE_STACK_ADDRESS 1
#endif
#endif
#ifdef GS_NATIVE_STACK_ADDRESS
/* Keep the SysV AMD64 red zone outside the 128 KiB safety reserve. */
#define GS_STACK_RESERVE_GUARD ((uintptr_t)(131072u + 128u))
#else
#define GS_STACK_RESERVE_GUARD ((uintptr_t)131072u)
#endif
static GS_NOINLINE __attribute__((cold)) void g_stack_check_init(void) {
    uintptr_t low = g_stack_check_low();
    g_native_stack_low = low;
    g_native_stack_guard = (low <= ~(uintptr_t)0 - GS_STACK_RESERVE_GUARD) ? (low + GS_STACK_RESERVE_GUARD) : ~(uintptr_t)0;
}
static GS_NOINLINE __attribute__((cold)) void g_stack_check_slow(uintptr_t here) {
    if (g_native_stack_guard == ~(uintptr_t)0) g_stack_check_init();
    if (here < g_native_stack_guard || here < g_native_stack_low) g_panic("native call stack overflow");
}
static GS_INLINE void g_stack_check(void) {
#ifdef GS_NATIVE_STACK_ADDRESS
    uintptr_t here=(uintptr_t)__builtin_stack_address();
    if(__builtin_expect(here<g_native_stack_guard,0)) g_stack_check_slow(here);
#else
    unsigned char here;
    if(__builtin_expect((uintptr_t)&here<g_native_stack_guard,0)) g_stack_check_slow((uintptr_t)&here);
#endif
}
#undef GS_NATIVE_STACK_ADDRESS
#undef GS_STACK_RESERVE_GUARD
static void *g_alloc(size_t n) {
    void *p=calloc(1,n+!n); if(!p) gs_panic("out of memory");
    GAllocation *a=malloc(sizeof *a); if(!a) gs_panic("out of memory");
    a->data=p; a->next=g_allocations; g_allocations=a;g_legacy_bytes+=n;return p;
}
static void g_region_pool_begin(int64_t regions) {
    g_region_count=regions;g_region_peak=0;g_legacy_bytes=0;g_region_base=0;g_fixed_region=(GRegion){0};
    g_regions=g_private_alloc((size_t)regions+1,sizeof *g_regions);
    if(!g_regions)gs_panic("out of memory allocating native region plan");
}
static void g_pool_buffer_trim(GPoolBuffer *buffer) {
    if (!buffer->used) {
        free(buffer->data);
        buffer->data=NULL;
        buffer->capacity=0;
    } else if (buffer->used < buffer->capacity / 2) {
        unsigned char *data=realloc(buffer->data,buffer->used);
        if (data) {
            buffer->data=data;
            buffer->capacity=buffer->used;
        }
    }
}

static void g_region_pool_release(void) {
    while (g_pool_buffers) {
        GPoolBuffer *buffer=g_pool_buffers;
        g_pool_buffers=buffer->next;
        free(buffer->data);
        free(buffer);
    }
    while(g_allocations) {GAllocation *a=g_allocations;g_allocations=a->next;free(a->data);free(a);}
    g_private_free(g_regions);g_regions=NULL;g_region_count=0;g_region_peak=0;g_legacy_bytes=0;g_region_base=0;
}
#if GS_NEED_THREADS
static void g_transfer_drop(void);
#endif
static void g_region_stats(void) {
#if GS_STACK_STATS
    uint64_t live=0,high_water=0;
    int64_t stacks=gs_nstks;
    if(g_fixed_region.base)stacks++;
    for(int64_t i=0;i<g_region_count;i++) {
        GRegion *region=&g_regions[i];
        if(region->base)stacks++;
        if(region->base && region->stack.top)live+=(uint64_t)(region->stack.top-region->base);
        high_water+=region->high_water;
    }
    uint64_t pool_capacity=0;
    for (GPoolBuffer *buffer=g_pool_buffers; buffer; buffer=buffer->next) {
        live+=buffer->used;
        pool_capacity+=sizeof *buffer+buffer->capacity;
    }
    gs_stack_stats(stacks);
    fprintf(stderr,"native region stats: plan=%lld reserved=%ld peak_slot=%lld live_bytes=%llu sum_region_high_water_bytes=%llu legacy_bytes=%llu pool_metadata_capacity_bytes=%llu\n",
        (long long)g_region_count,G_REGION_COUNT(),(long long)g_region_peak,(unsigned long long)live,
        (unsigned long long)high_water,(unsigned long long)g_legacy_bytes,(unsigned long long)pool_capacity);
#endif
}
static GS_NORETURN void g_exit(int64_t code) {
    g_region_stats();gs_exit(code);
}
static void g_runtime_stop(void) {
    if(!g_runtime_active)return;
    g_runtime_active=0;
    g_region_stats();
#if GS_NEED_THREADS
    g_transfer_drop();
#endif
    gs_release_regions();g_region_pool_release();
    g_argc=0;g_argv=NULL;
}
static void g_host_stop(void) {
    if(!g_runtime_active)return;
    g_region_stats();
#if GS_NEED_THREADS
    g_transfer_drop();
#endif
    gs_rt_stop();
    g_region_pool_release();
    g_runtime_active=0;
    g_argc=0;g_argv=NULL;
}
static void g_cleanup(void) { g_runtime_stop(); }
static void g_runtime_start(int argc,char **argv,int64_t regions,int64_t worker_regions) {
    static int g_atexit_registered;
    g_stack_check_init();
    g_argc=argc;g_argv=argv;g_region_count=regions;g_runtime_active=1;
    gs_rt_start(argc,argv,GS_STACK_RESERVE,GS_STACK_GAP,GS_STACK_BUDGET,regions+1,worker_regions+1);
    g_region_pool_begin(regions);
    if(!g_atexit_registered){g_atexit_registered=1;atexit(g_cleanup);}
}
static GRegion *g_region_slot(int64_t slot) {
    if(slot<0 || slot>=g_region_count)g_panic("native region plan exhausted");
    if(slot+1>g_region_peak)g_region_peak=slot+1;
    return &g_regions[slot];
}
static GRegion *g_region(int64_t slot) {
    GRegion *region=g_region_slot(slot);
    if(!region->base)g_region_map(region);
    return region;
}
static unsigned char *g_fixed_alloc(size_t bytes) {
    GRegion *region=&g_fixed_region;
    if(!region->base) {
        gs_stack_init(&region->stack);region->base=region->stack.top;
        region->usable=G_REGION_USABLE();
    }
    size_t offset=(size_t)(region->stack.top-region->base);
    if(offset>SIZE_MAX-15)g_panic("fixed value size overflow");
    offset=(offset+15)&~(size_t)15;
    if(bytes>region->usable || offset>region->usable-bytes)g_panic("fixed value region exhausted");
    unsigned char *data=region->base+offset;region->stack.top=data+bytes;
#if !defined(GS_NO_HIGH_WATER)
    uint64_t used=(uint64_t)(region->stack.top-region->base);
    if(used>region->high_water)region->high_water=used;
#endif
    return data;
}
static GFixed g_fixed_begin(size_t bytes,int zero) {
    unsigned char *previous=g_fixed_region.stack.top;
    unsigned char *data=g_fixed_alloc(bytes);
    if(zero && bytes)memset(data,0,bytes);
    return (GFixed){data,previous};
}
static void g_fixed_release(GFixed *value) {
    unsigned char *previous=value->previous;
    if(!previous)previous=g_fixed_region.base;
    if(g_fixed_region.stack.top>previous)g_fixed_region.stack.top=previous;
}
static GArray g_array(int64_t slot) {
    GRegion *region=g_region_slot(slot);region->capacity=0;region->width=0;
#ifndef G_NO_POOLS
    region->freelist=NULL;region->free_count=0;region->free_mode=0;
#endif
    region->entry=region->stack.top;unsigned char *data=region->stack.top;if(!region->base)data=&g_empty_byte;
    GArray value={data,0,region};return value;
}
static GArray g_mapped_array(int64_t slot) {
    g_region(slot);return g_array(slot);
}
static unsigned char *g_tail_prefix_begin(int64_t slot,int64_t prefix_bytes) {
    GRegion *region=g_region(slot);
    if(prefix_bytes<0)g_panic("invalid prefix size");
    size_t offset=(size_t)(region->stack.top-region->base);
    if((uint64_t)prefix_bytes>region->usable || offset>region->usable-(size_t)prefix_bytes)g_panic("data stack overflow");
    unsigned char *hdr=region->stack.top;
    if(prefix_bytes)memset(hdr,0,(size_t)prefix_bytes);
    region->stack.top=hdr+(size_t)prefix_bytes;
#if !defined(GS_NO_HIGH_WATER)
    uint64_t used=(uint64_t)(region->stack.top-region->base);
    if(used>region->high_water)region->high_water=used;
#endif
    return hdr;
}
/* A function can restore the same region range at many scope exits. Share
   the watermark loops instead of expanding pool bookkeeping at every exit. */
static GS_NOINLINE void g_mark_regions_slow(int64_t base,int64_t count,GWatermark *marks) {
    if(__builtin_expect(base<0 || count<0 || base>g_region_count-count,0))g_panic("invalid native region watermark");
    for(int64_t i=0;i<count;i++) {
        GRegion *r=&g_regions[base+i];
#ifdef G_NO_POOLS
        marks[i]=(GWatermark){r->stack.top,r->capacity,r->width,r->entry};
#else
        marks[i]=(GWatermark){r->stack.top,r->capacity,r->width,r->entry,r->freelist,r->free_count,r->free_mode,0,0};
        if (__builtin_expect(r->pool_buffer!=NULL,0)) {
            marks[i].pool_entry=r->pool_buffer->entry;
            marks[i].pool_used=r->pool_buffer->used;
        }
#endif
    }
}
static GS_INLINE void g_mark_regions(int64_t base,int64_t count,GWatermark *marks) {
    if (count == 0) {
        if(__builtin_expect((uint64_t)base>(uint64_t)g_region_count,0))g_panic("invalid native region watermark");
        return;
    }
    if (count == 1) {
        if(__builtin_expect((uint64_t)base>=(uint64_t)g_region_count,0))g_panic("invalid native region watermark");
        GRegion *r=&g_regions[base];
#ifdef G_NO_POOLS
        marks[0]=(GWatermark){r->stack.top,r->capacity,r->width,r->entry};
#else
        marks[0]=(GWatermark){r->stack.top,r->capacity,r->width,r->entry,r->freelist,r->free_count,r->free_mode,0,0};
        if (__builtin_expect(r->pool_buffer!=NULL,0)) {
            marks[0].pool_entry=r->pool_buffer->entry;
            marks[0].pool_used=r->pool_buffer->used;
        }
#endif
        return;
    }
    g_mark_regions_slow(base,count,marks);
}
static GS_NOINLINE void g_restore_regions_slow(int64_t base,int64_t count,const GWatermark *marks) {
    g_region_base=base;
    for(int64_t i=0;i<count;i++) {
        GRegion *r=&g_regions[base+i];r->stack.top=marks[i].top;
        if(!r->stack.top)r->stack.top=r->base;
#ifdef G_NO_POOLS
        r->capacity=marks[i].capacity;r->width=marks[i].width;r->entry=marks[i].entry;
#else
        r->capacity=marks[i].capacity;r->width=marks[i].width;r->entry=marks[i].entry;r->freelist=marks[i].freelist;r->free_count=marks[i].free_count;r->free_mode=marks[i].free_mode;
        if (__builtin_expect(r->pool_buffer!=NULL,0)) {
            GPoolBuffer *buffer=r->pool_buffer;
            buffer->entry=marks[i].pool_entry;
            buffer->used=marks[i].pool_used;
            if (buffer->capacity > 65536 && buffer->used < buffer->capacity / 4)
                g_pool_buffer_trim(buffer);
        }
#endif
    }
}
static GS_INLINE void g_restore_regions(int64_t base,int64_t count,const GWatermark *marks) {
    if (count == 0) { g_region_base=base; return; }
    if (count == 1) {
        g_region_base=base;
        GRegion *r=&g_regions[base];r->stack.top=marks[0].top;
        if(!r->stack.top)r->stack.top=r->base;
#ifdef G_NO_POOLS
        r->capacity=marks[0].capacity;r->width=marks[0].width;r->entry=marks[0].entry;
#else
        r->capacity=marks[0].capacity;r->width=marks[0].width;r->entry=marks[0].entry;r->freelist=marks[0].freelist;r->free_count=marks[0].free_count;r->free_mode=marks[0].free_mode;
        if (__builtin_expect(r->pool_buffer!=NULL,0)) {
            GPoolBuffer *buffer=r->pool_buffer;
            buffer->entry=marks[0].pool_entry;
            buffer->used=marks[0].pool_used;
            if (buffer->capacity > 65536 && buffer->used < buffer->capacity / 4)
                g_pool_buffer_trim(buffer);
        }
#endif
        return;
    }
    g_restore_regions_slow(base,count,marks);
}
static GS_NOINLINE __attribute__((cold)) void g_hdr_changed_tramp(GRef address) {
    g_header_changed_slow(address, g_publication_top);
}
static GS_INLINE void g_header_changed(GRef address) {
    if(__builtin_expect(!g_publication_top,1))return;
    g_hdr_changed_tramp(address);
}
static GS_INLINE void g_map_header(GPublication *link,GRef source,GRef target) {
    if(source==target)return;
    *link=(GPublication){g_publication_top,source,target};g_publication_top=link;
}
#define g_ref(p) ((GRef)(p))
#define g_ptr(r) (r)
static GS_INLINE unsigned char *g_address(GRef ref) { if(__builtin_expect(!ref,0))g_panic("null reference");return ref; }
static GS_INLINE GRegion *g_array_region(GRef header) {
    GRegion *reg;memcpy(&reg,g_address(header)+offsetof(GArray,region),sizeof reg);return reg;
}
static GS_INLINE GRef g_offset(GRef ref,int64_t offset) {
    if(__builtin_expect(offset<0,0))g_panic("negative reference offset");
    if(!offset)return ref;
    if(__builtin_expect(!ref,0))g_panic("null reference");
    return ref+(size_t)offset;
}
#define g_owner(r) (r)
static GS_INLINE GRef g_moving(GRef root,int64_t offset) {
    unsigned char *base;memcpy(&base,g_address(root),sizeof base);
    if(__builtin_expect(offset<0,0))g_panic("negative reference offset");if(!base && !offset)return g_ref(&g_empty_byte);return g_ref(base+offset);
}
static GS_INLINE uint64_t g_read_length(const void *p,int n) { uint64_t v=0; memcpy(&v,p,n); return v; }
static GS_INLINE void g_write_length(void *p,int n,uint64_t v) { memcpy(p,&v,n); }
static GS_INLINE int64_t g_len_ptr(const unsigned char *p,int kind,int64_t fixed,int prefix) {
    if(kind==3 || kind==4) { int64_t len; memcpy(&len,p+offsetof(GArray,len),sizeof len); return len; }
    if(kind==5) { int64_t len; memcpy(&len,p+offsetof(GSlice,len),sizeof len); return len; }
    if(kind==0) return fixed;
    if(kind==2 && fixed<0)return (int64_t)g_read_length(p+4,4);
    if(kind==2) return (int64_t)g_read_length(p,prefix);
    uint64_t count;if(prefix)count=g_read_length(p,prefix);else count=gs_uleb_read(p);
    if(__builtin_expect(count>INT64_MAX,0))g_panic("array length exceeds native range");return (int64_t)count;
}
static GS_INLINE int64_t g_len(GRef r,int kind,int64_t fixed,int prefix) {
    if(kind==0) return fixed;
    return g_len_ptr(g_address(r),kind,fixed,prefix);
}
static GS_INLINE int64_t g_len_nn(GRef r,int kind,int64_t fixed,int prefix) {
    if(kind==0) return fixed;
    return g_len_ptr(g_ptr(r),kind,fixed,prefix);
}
static GS_INLINE int64_t g_cap(GRef r,int kind,int64_t fixed) {
    if(kind==2 && fixed<0)return (int64_t)g_read_length(g_address(r),4);
    if(kind==0) return fixed;
    if(kind==2 && fixed>=0) return fixed;
    GRegion *reg; memcpy(&reg,g_address(r)+offsetof(GArray,region),sizeof reg);if(!reg)return 0;return reg->capacity;
}
static GS_INLINE GRef g_element_unchecked_ptr(unsigned char *p,int kind,int64_t fixed,int prefix,int64_t width,int64_t index) {
    if(kind==3 || kind==4) {
        unsigned char *base; memcpy(&base,p+offsetof(GArray,data),sizeof base);
        if(!width) return base?base:&g_empty_byte;
        return base+(uint64_t)index*(uint64_t)width;
    }
    if(kind==5) { GRef base; memcpy(&base,p+offsetof(GSlice,base),sizeof base); return base+(uint64_t)index*(uint64_t)width; }
    if(kind==0) return p+(uint64_t)index*(uint64_t)width;
    int64_t bytes=prefix;
    if(kind==1 && !bytes)bytes=gs_uleb_size(p);
    if(kind==2 && fixed<0)bytes=8;
    return p+(uint64_t)bytes+(uint64_t)index*(uint64_t)width;
}
static GS_INLINE GRef g_element_unchecked(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index) {
    return g_element_unchecked_ptr(g_address(r),kind,fixed,prefix,width,index);
}
static GS_INLINE GRef g_element_unchecked_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index) {
    return g_element_unchecked_ptr(g_ptr(r),kind,fixed,prefix,width,index);
}
static GS_INLINE GRef g_element_at_ptr(unsigned char *p,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end,const char *file,int line) {
    if(kind==3 || kind==4) {
        int64_t len; memcpy(&len,p+offsetof(GArray,len),sizeof len);
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,file,line);
        unsigned char *data; memcpy(&data,p+offsetof(GArray,data),sizeof data);
        if(!width) return data?data:&g_empty_byte;
        if(allow_end && !data) return &g_empty_byte;
        return data+(uint64_t)index*(uint64_t)width;
    }
    if(kind==5) {
        int64_t len; memcpy(&len,p+offsetof(GSlice,len),sizeof len);
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,file,line);
        GRef base; memcpy(&base,p+offsetof(GSlice,base),sizeof base);
        return base+(uint64_t)index*(uint64_t)width;
    }
    if(kind==0) {
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)fixed):((uint64_t)index>=(uint64_t)fixed),0)) g_index_fail(index,fixed,file,line);
        return p+(uint64_t)index*(uint64_t)width;
    }
    int64_t len=g_len_ptr(p,kind,fixed,prefix);
    if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,file,line);
    int64_t bytes=prefix;
    if(kind==1 && !bytes)bytes=gs_uleb_size(p);
    if(kind==2 && fixed<0)bytes=8;
    if(__builtin_expect(width && index>(INT64_MAX-bytes)/width,0))g_panic("array offset overflow");
    return p+(uint64_t)bytes+(uint64_t)index*(uint64_t)width;
}
static GS_INLINE GRef g_element_at(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end,const char *file,int line) {
    return g_element_at_ptr(g_address(r),kind,fixed,prefix,width,index,allow_end,file,line);
}
static GS_INLINE GRef g_element_at_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end,const char *file,int line) {
    return g_element_at_ptr(g_ptr(r),kind,fixed,prefix,width,index,allow_end,file,line);
}
static GS_INLINE GRef g_element(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end) {
    return g_element_at(r,kind,fixed,prefix,width,index,allow_end,NULL,0);
}
static GS_INLINE GRef g_element_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end) {
    return g_element_at_ptr(g_ptr(r),kind,fixed,prefix,width,index,allow_end,NULL,0);
}
static GS_INLINE GRef g_slot(GRef header,int kind,int64_t fixed,int prefix,int64_t width,int64_t index) {
    if(kind==2 && fixed<0)return g_offset(header,8+index*width);
    if(kind==0)return g_offset(header,index*width);
    if(kind==2 && fixed>=0)return g_offset(header,prefix+index*width);
    return g_moving(header,index*width);
}
static GS_INLINE GSlice g_view_ptr(unsigned char *p,int kind,int64_t fixed,int prefix,int64_t width) {
    if(kind==3 || kind==4) {
        GArray a; memcpy(&a,p,sizeof a);
        GRef base=a.data?a.data:&g_empty_byte;
        return (GSlice){base,a.len};
    }
    if(kind==5) { GSlice s; memcpy(&s,p,sizeof s); return s; }
    GSlice s={g_element_at_ptr(p,kind,fixed,prefix,width,0,1,NULL,0),g_len_ptr(p,kind,fixed,prefix)};
    return s;
}
static GS_INLINE GSlice g_view(GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    return g_view_ptr(g_address(r),kind,fixed,prefix,width);
}
static GS_INLINE GSlice g_view_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    return g_view_ptr(g_ptr(r),kind,fixed,prefix,width);
}
static GS_INLINE void g_array_resolve(GArray *a) {
    if(a->data==&g_empty_byte && a->region && a->region->base)a->data=a->region->base;
}
static GS_INLINE void g_array_place(GRef r) { g_array_place_impl(r, g_publication_top); }
static GS_INLINE void g_reserve(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t count) {
    if(count<0 || (width && count>INT64_MAX/width)) g_panic("invalid capacity");
    if(kind==2) { if(count>g_cap(r,kind,fixed)) g_panic("limited array capacity exceeded"); return; }
    if(kind!=3 && kind!=4) g_panic("array cannot grow");
    GArray a; memcpy(&a,g_address(r),sizeof a);
    if(!a.region)g_panic("array has no receiving region");
    uint64_t bytes=(uint64_t)count*(uint64_t)width;
    size_t offset=(size_t)((uintptr_t)a.data-(uintptr_t)a.region->base);
    if(bytes>a.region->usable || offset>a.region->usable-bytes) { g_reserve_outside(r,width,count,g_publication_top);return; }
    if(count>a.region->capacity)a.region->capacity=count;
    a.region->width=width;
    a.region->stack.top=a.data+(size_t)a.region->capacity*(size_t)width;
#if !defined(GS_NO_HIGH_WATER)
    uint64_t used=(uint64_t)(a.region->stack.top-a.region->base);
    if(used>a.region->high_water)a.region->high_water=used;
#endif
}
static GS_NOINLINE __attribute__((cold)) GRef g_push_slot_tramp(GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    return g_push_slot_slow(r,kind,fixed,prefix,width,g_publication_top);
}
static GS_NOINLINE __attribute__((cold)) GRef g_push_tramp(GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v) {
    return g_push_slow(r,kind,fixed,prefix,width,v,g_publication_top);
}
static GS_NOINLINE __attribute__((cold)) void g_append_slice_tramp(GRef dst,int kind,int64_t width,GSlice src) {
    g_append_slice_slow(dst,kind,width,src,g_publication_top);
}
static GS_NOINLINE __attribute__((cold)) void g_append_fixed_tramp(GRef dst,int kind,int64_t fixed,int prefix,int64_t width,GRef src,int skind,int64_t sfixed,int sprefix) {
    g_append_fixed_slow(dst,kind,fixed,prefix,width,src,skind,sfixed,sprefix,g_publication_top);
}
static GS_NOINLINE __attribute__((cold)) void g_append_bytes_tramp(GRef r,int kind,int64_t fixed,int prefix,const void *data,int64_t count) {
    g_append_bytes_impl(r,kind,fixed,prefix,data,count,g_publication_top);
}
static GS_INLINE void g_set_len_ptr(unsigned char *hp,GRef r,int kind,int64_t fixed,int prefix,int64_t count) {
    if(kind==2 && fixed<0){if(__builtin_expect(count<0 || count>g_cap(r,kind,fixed),0))g_panic("limited array capacity exceeded");g_write_length(hp+4,4,(uint64_t)count);}
    else if(kind==2 && fixed>=0) g_write_length(hp,prefix,(uint64_t)count);
    else {
        memcpy(hp+offsetof(GArray,len),&count,sizeof count);
        if(kind==3 || kind==4) {
            GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
            unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
            if(reg && data!=&g_empty_byte)reg->stack.top=data+(size_t)count*(size_t)reg->width;
        }
        g_header_changed(r);
    }
}
static GS_INLINE void g_set_len(GRef r,int kind,int64_t fixed,int prefix,int64_t count) {
    g_set_len_ptr(g_address(r),r,kind,fixed,prefix,count);
}
static GS_INLINE void g_set_len_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t count) {
    g_set_len_ptr(g_ptr(r),r,kind,fixed,prefix,count);
}
static GS_INLINE void g_begin_builder(GRef ref) {
    unsigned char *hp=g_address(ref); GArray value;memcpy(&value,hp,sizeof value);value.len=0;
    if(value.region && value.data!=&g_empty_byte)value.region->stack.top=value.data;
    memcpy(hp,&value,sizeof value);
}
static GS_INLINE void g_keep_array(GRef r) {
    GRegion *reg=g_array_region(r);
    if(reg)reg->keep_gen=g_keep_gen;
}
static GS_INLINE void g_array_abandon(GRef r) {
    unsigned char *hp=g_address(r); GArray a; memcpy(&a,hp,sizeof a);
    if(a.region && g_keep_gen && a.region->keep_gen==g_keep_gen) return;
    a.len=0;
    if(a.region && a.data && a.data!=&g_empty_byte) a.region->stack.top=a.data;
    memcpy(hp,&a,sizeof a); g_header_changed(r);
}
static GS_INLINE GRef g_push_slot_ptr(unsigned char *hp,GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    if((kind==3 || kind==4) && width>0 && (uint64_t)width<=GS_STACK_GAP) {
        unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
        GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
        if(__builtin_expect(data!=&g_empty_byte && reg!=NULL,1)) {
            int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
            unsigned char *dst=data+(uint64_t)len*(uint64_t)width;
            int64_t next=len+1;
            memcpy(hp+offsetof(GArray,len),&next,sizeof next);
            if(next>reg->capacity) reg->capacity=next;
            reg->width=width;
            reg->stack.top=dst+(size_t)width;
#if !defined(GS_NO_HIGH_WATER)
            uint64_t nused=(uint64_t)((uintptr_t)(dst+(size_t)width)-(uintptr_t)reg->base);
            if(nused>reg->high_water)reg->high_water=nused;
#endif
            g_header_changed(r);
            return dst;
        }
    }
    return g_push_slot_tramp(r,kind,fixed,prefix,width);
}
static GS_INLINE GRef g_push_slot(GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    return g_push_slot_ptr(g_address(r),r,kind,fixed,prefix,width);
}
static GS_INLINE GRef g_push_slot_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width) {
    return g_push_slot_ptr(g_ptr(r),r,kind,fixed,prefix,width);
}
static GS_INLINE GRef g_push_ptr(unsigned char *hp,GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v) {
    if((kind==3 || kind==4) && width>0) {
        unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
        GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
        if((uint64_t)width<=GS_STACK_GAP) {
            if(__builtin_expect(data!=&g_empty_byte && reg!=NULL,1)) {
                int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
                unsigned char *dst=data+(uint64_t)len*(uint64_t)width;
                memcpy(dst,v,(size_t)width);
                int64_t next=len+1;
                memcpy(hp+offsetof(GArray,len),&next,sizeof next);
                if(next>reg->capacity) reg->capacity=next;
                reg->width=width;
                reg->stack.top=dst+(size_t)width;
#if !defined(GS_NO_HIGH_WATER)
                uint64_t nused=(uint64_t)((uintptr_t)(dst+(size_t)width)-(uintptr_t)reg->base);
                if(nused>reg->high_water)reg->high_water=nused;
#endif
                g_header_changed(r);
                return dst;
            }
        } else if(__builtin_expect(reg!=NULL,1)) {
            int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
            unsigned char *dst=data+(size_t)len*(size_t)width;
            size_t avail=reg->usable;
            size_t used=(size_t)((uintptr_t)dst-(uintptr_t)reg->base);
            if(__builtin_expect(avail>=(size_t)width && used<=avail-(size_t)width,1)) {
                memcpy(dst,v,(size_t)width);
                int64_t next=len+1;
                memcpy(hp+offsetof(GArray,len),&next,sizeof next);
                if(next>reg->capacity) reg->capacity=next;
                reg->width=width;
                reg->stack.top=dst+(size_t)width;
#if !defined(GS_NO_HIGH_WATER)
                uint64_t nused=(uint64_t)(used+(size_t)width);
                if(nused>reg->high_water)reg->high_water=nused;
#endif
                g_header_changed(r);
                return dst;
            }
        }
    }
    return g_push_tramp(r,kind,fixed,prefix,width,v);
}
static GS_INLINE GRef g_push(GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v) {
    return g_push_ptr(g_address(r),r,kind,fixed,prefix,width,v);
}
static GS_INLINE GRef g_push_nn(GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v) {
    return g_push_ptr(g_ptr(r),r,kind,fixed,prefix,width,v);
}
static GS_INLINE void g_append_slice_ptr(unsigned char *hp,GRef dst,int kind,int64_t width,GSlice src) {
    int64_t count=src.len;
    if(__builtin_expect(count<=0,0)) { if(!count) return; g_panic("array length overflow"); }
    if(width>0 && __builtin_expect((uint64_t)count<=(uint64_t)(GS_STACK_GAP/(size_t)width),1)) {
        unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
        GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
        if(__builtin_expect(data!=&g_empty_byte && reg!=NULL,1)) {
            int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
            unsigned char *out=data+(size_t)len*(size_t)width;
            size_t bytes=(size_t)count*(size_t)width;
            memmove(out,g_ptr(src.base),bytes);
            int64_t next=len+count;
            memcpy(hp+offsetof(GArray,len),&next,sizeof next);
            if(next>reg->capacity)reg->capacity=next;
            reg->width=width;
            reg->stack.top=out+bytes;
#if GS_STACK_STATS
            uint64_t nused=(uint64_t)((uintptr_t)(out+bytes)-(uintptr_t)reg->base);
            if(nused>reg->high_water)reg->high_water=nused;
#endif
            g_header_changed(dst);
            return;
        }
    }
    g_append_slice_tramp(dst,kind,width,src);
}
static GS_INLINE void g_append_slice(GRef dst,int kind,int64_t width,GSlice src) {
    g_append_slice_ptr(g_address(dst),dst,kind,width,src);
}
static GS_INLINE void g_append_slice_nn(GRef dst,int kind,int64_t width,GSlice src) {
    g_append_slice_ptr(g_ptr(dst),dst,kind,width,src);
}
static GS_INLINE void g_append_bytes_lit_ptr(unsigned char *hp,GRef dst,int kind,const void *src,int64_t count) {
    if(count<=0) return;
    if((uint64_t)count<=GS_STACK_GAP) {
        unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
        GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
        if(__builtin_expect(data!=&g_empty_byte && reg!=NULL,1)) {
            int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
            unsigned char *out=data+(size_t)len;
            memcpy(out,src,(size_t)count);
            int64_t next=len+count;
            memcpy(hp+offsetof(GArray,len),&next,sizeof next);
            if(next>reg->capacity)reg->capacity=next;
            reg->width=1;
            reg->stack.top=out+(size_t)count;
#if GS_STACK_STATS
            uint64_t nused=(uint64_t)((uintptr_t)(out+(size_t)count)-(uintptr_t)reg->base);
            if(nused>reg->high_water)reg->high_water=nused;
#endif
            g_header_changed(dst);
            return;
        }
    }
    g_append_bytes_tramp(dst,kind,-1,0,src,count);
}
static GS_INLINE void g_append_bytes_lit(GRef dst,int kind,const void *src,int64_t count) {
    g_append_bytes_lit_ptr(g_address(dst),dst,kind,src,count);
}
static GS_INLINE void g_append_bytes_lit_nn(GRef dst,int kind,const void *src,int64_t count) {
    g_append_bytes_lit_ptr(g_ptr(dst),dst,kind,src,count);
}
static GS_INLINE void g_append_fixed_ptr(unsigned char *hp,GRef dst,int kind,int64_t fixed,int prefix,int64_t width,unsigned char *sp,GRef src,int skind,int64_t sfixed,int sprefix) {
    if((kind==3 || kind==4) && width>0) {
        int64_t count=g_len_ptr(sp,skind,sfixed,sprefix);
        if(__builtin_expect(!count,0)) return;
        if(__builtin_expect(count>0 && (uint64_t)count<=(uint64_t)(GS_STACK_GAP/(size_t)width),1)) {
            unsigned char *data; memcpy(&data,hp+offsetof(GArray,data),sizeof data);
            GRegion *reg; memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
            if(__builtin_expect(data!=&g_empty_byte && reg!=NULL,1)) {
                int64_t len; memcpy(&len,hp+offsetof(GArray,len),sizeof len);
                unsigned char *out=data+(size_t)len*(size_t)width;
                size_t bytes=(size_t)count*(size_t)width;
                const unsigned char *in=g_ptr(g_element_unchecked_ptr(sp,skind,sfixed,sprefix,width,0));
                memmove(out,in,bytes);
                int64_t next=len+count;
                memcpy(hp+offsetof(GArray,len),&next,sizeof next);
                if(next>reg->capacity)reg->capacity=next;
                reg->width=width;
                reg->stack.top=out+bytes;
#if GS_STACK_STATS
                uint64_t nused=(uint64_t)((uintptr_t)(out+bytes)-(uintptr_t)reg->base);
                if(nused>reg->high_water)reg->high_water=nused;
#endif
                g_header_changed(dst);
                return;
            }
        }
    }
    g_append_fixed_tramp(dst,kind,fixed,prefix,width,src,skind,sfixed,sprefix);
}
static GS_INLINE void g_append_fixed(GRef dst,int kind,int64_t fixed,int prefix,int64_t width,GRef src,int skind,int64_t sfixed,int sprefix) {
    g_append_fixed_ptr(g_address(dst),dst,kind,fixed,prefix,width,g_address(src),src,skind,sfixed,sprefix);
}
static GS_INLINE void g_append_fixed_nn(GRef dst,int kind,int64_t fixed,int prefix,int64_t width,GRef src,int skind,int64_t sfixed,int sprefix) {
    g_append_fixed_ptr(g_ptr(dst),dst,kind,fixed,prefix,width,g_ptr(src),src,skind,sfixed,sprefix);
}
static GS_INLINE void g_append_bytes(GRef r,int kind,int64_t fixed,int prefix,const void *data,int64_t count) {
    g_append_bytes_impl(r,kind,fixed,prefix,data,count,g_publication_top);
}
/* Keep one buffer growth and copy path for all formatted values. */
static GS_NOINLINE void g_bytes(GArray *out,const void *p,int64_t n) {
    if(__builtin_expect(n<=0,0)) return;
    GRegion *reg=out->region;
    if(__builtin_expect(reg!=NULL,1)) {
        unsigned char *dst=out->data+(size_t)out->len;
        size_t avail=reg->usable;
        size_t used=(size_t)((uintptr_t)dst-(uintptr_t)reg->base);
        if(__builtin_expect((uint64_t)n<=(uint64_t)avail && used<=avail-(size_t)n,1)) {
            memmove(dst,p,(size_t)n);
            int64_t next=out->len+n;
            out->len=next;
            if(next>reg->capacity)reg->capacity=next;
            reg->width=1;
            reg->stack.top=dst+(size_t)n;
#if GS_STACK_STATS
            uint64_t nused=(uint64_t)(used+(size_t)n);
            if(nused>reg->high_water)reg->high_water=nused;
#endif
            return;
        }
    }
    g_bytes_slow(out,p,n,g_publication_top);
}
static GClosure *g_closure(void *function,int64_t n) { GClosure *c=g_alloc(sizeof *c+(size_t)n*sizeof(GRef)); c->function=function; c->count=n; return c; }
typedef struct GActivation {
    struct GActivation *parent; int64_t base,count; GWatermark *marks;GPublication *publications;unsigned char *fixed;
} GActivation;
G_SHARED GS_TLS GActivation *g_activation_top;
static GS_INLINE void g_activation_enter(GActivation *frame,int64_t base,int64_t count,GWatermark *marks) {
    *frame=(GActivation){g_activation_top,base,count,marks,g_publication_top,g_fixed_region.stack.top};
    g_mark_regions(base,count,marks);g_activation_top=frame;
}
static GS_INLINE void g_activation_leave(GActivation *frame) {
    g_fixed_region.stack.top=frame->fixed;if(!g_fixed_region.stack.top)g_fixed_region.stack.top=g_fixed_region.base;
    g_restore_regions(frame->base,frame->count,frame->marks);g_activation_top=frame->parent;g_publication_top=frame->publications;
}
typedef struct GReturnFrame {
    struct GReturnFrame *parent;int64_t function;jmp_buf jump;void *result;size_t size;
    void (*publish)(void *,const void *);GActivation *activation;
} GReturnFrame;
G_SHARED GS_TLS GReturnFrame *g_return_top;
static void *g_return_destination(int64_t function) {
    GReturnFrame *frame=g_return_top;while(frame && frame->function!=function)frame=frame->parent;
    if(!frame)g_panic("nonlocal return target is not active");return frame->result;
}
static void g_throw(int64_t function,const void *value,size_t size) {
    GReturnFrame *f=g_return_top;
    while(f && f->function!=function)f=f->parent;
    if(!f || f->size!=size)g_panic("nonlocal return target is not active");
    if(size)f->publish(f->result,value);
    while(g_activation_top && g_activation_top!=f->activation)g_activation_leave(g_activation_top);
    g_return_top=f;longjmp(f->jump,1);
}
static GS_INLINE int64_t g_div(int64_t a,int64_t b,const char *file,int line) { if(__builtin_expect(!b,0)) g_panic_at("division by zero",file,line); if(__builtin_expect(a==INT64_MIN && b==-1,0)) g_panic_at("integer overflow in division",file,line); return a/b; }
static GS_INLINE int64_t g_mod(int64_t a,int64_t b,const char *file,int line) { if(__builtin_expect(!b,0)) g_panic_at("division by zero",file,line); if(__builtin_expect(a==INT64_MIN && b==-1,0)) return 0; int64_t r=a%b; if(r<0) { uint64_t magnitude=(uint64_t)b; if(b<0) magnitude=0-magnitude; return (int64_t)((uint64_t)r+magnitude); } return r; }
static GS_INLINE uint64_t g_udiv(uint64_t a,uint64_t b,const char *file,int line) { if(__builtin_expect(!b,0)) g_panic_at("division by zero",file,line); return a/b; }
static GS_INLINE uint64_t g_umod(uint64_t a,uint64_t b,const char *file,int line) { if(__builtin_expect(!b,0)) g_panic_at("division by zero",file,line); return a%b; }
static inline void g_print_bytes(GArray *out,const void *p,int64_t n) { if(out) g_bytes(out,p,n); else if(n) fwrite(p,1,(size_t)n,stdout); }
static inline void g_print_text(GArray *out,const char *s) { g_print_bytes(out,s,(int64_t)strlen(s)); }
#ifdef GS_UNWINDING
G_SHARED GS_TLS int64_t g_throw_target;
static void g_throw_resume(void) {
    GReturnFrame *f=g_return_top;
    while(f && f->function!=g_throw_target && f->function!=-1)f=f->parent;
    if(!f)g_panic("nonlocal return target is not active");
    while(g_activation_top && g_activation_top!=f->activation)g_activation_leave(g_activation_top);
    g_return_top=f;longjmp(f->jump,1);
}
static void g_throw_through(int64_t function,const void *value,size_t size) {
    GReturnFrame *f=g_return_top;
    while(f && f->function!=function)f=f->parent;
    if(!f || f->size!=size)g_panic("nonlocal return target is not active");
    if(size)f->publish(f->result,value);
    g_throw_target=function;g_throw_resume();
}
#endif
#ifdef GS_DEBUG
static __int128 g_signed_min(int bits) { return -((__int128)1<<(bits-1)); }
static __int128 g_signed_max(int bits) { return ((__int128)1<<(bits-1))-1; }
static int64_t g_checked_binary(int64_t a,int64_t b,int bits,int op,const char *file,int line) {
    __int128 r=0;const char *text="?";
    if(op==21){r=(__int128)a+b;text="+";}
    else if(op==22){r=(__int128)a-b;text="-";}
    else if(op==23){r=(__int128)a*b;text="*";}
    else if(op==24){if(!b)g_debug_fail(file,line,"division by zero");if(a==INT64_MIN&&b==-1)g_debug_fail(file,line,"integer overflow in division");r=a/b;text="/";}
    if(r<g_signed_min(bits)||r>g_signed_max(bits))g_debug_fail(file,line,"integer overflow (debug): %" PRId64 " %s %" PRId64 " at i%d",a,text,b,bits);
    return (int64_t)r;
}
static int64_t g_checked_neg(int64_t a,int bits,const char *file,int line) {
    __int128 r=-(__int128)a;
    if(r<g_signed_min(bits)||r>g_signed_max(bits))g_debug_fail(file,line,"integer overflow (debug): -(%" PRId64 ") at i%d",a,bits);
    return (int64_t)r;
}
static uint64_t g_unsigned_max(int bits) { if(bits==64)return UINT64_MAX;return (UINT64_C(1)<<bits)-1; }
static uint64_t g_checked_cast_i(int64_t v,int bits,int uns,const char *file,int line) {
    int bad=0;if(uns){if(v<0||(uint64_t)v>g_unsigned_max(bits))bad=1;}
    else if((__int128)v<g_signed_min(bits)||(__int128)v>g_signed_max(bits))bad=1;
    if(bad){char kind='i';if(uns)kind='u';g_debug_fail(file,line,"as conversion out of range (debug): %" PRId64 " as %c%d",v,kind,bits);}
    return (uint64_t)v;
}
static uint64_t g_checked_cast_u(uint64_t v,int bits,int uns,const char *file,int line) {
    uint64_t hi=g_unsigned_max(bits);if(!uns)hi=(uint64_t)g_signed_max(bits);
    if(v>hi){char kind='i';if(uns)kind='u';g_debug_fail(file,line,"as conversion out of range (debug): %" PRIu64 " as %c%d",v,kind,bits);}
    return v;
}
static void g_cast_float_fail(const char *why,double v,int f32,int bits,int uns,const char *file,int line) {
    uint8_t text[64];int64_t count;char kind='i';if(uns)kind='u';
    if(f32)count=gs_fmt_f32(text,(float)v);else count=gs_fmt_f64(text,v);text[count]=0;
    g_debug_fail(file,line,"as conversion %s (debug): %s as %c%d",why,(char*)text,kind,bits);
}
static uint64_t g_checked_cast_f(double v,int f32,int bits,int uns,const char *file,int line) {
    if(uns&&bits==64){
        if(!(v>=0&&v<18446744073709551616.0))g_cast_float_fail("out of range",v,f32,bits,uns,file,line);
        uint64_t value=(uint64_t)v;
        if((double)value!=v)g_cast_float_fail("changes the value",v,f32,bits,uns,file,line);
        return value;
    }
    if(!(v>=-9223372036854775808.0&&v<9223372036854775808.0))g_cast_float_fail("out of range",v,f32,bits,uns,file,line);
    int64_t value=(int64_t)v;int bad=0;
    if(uns){if(value<0||(uint64_t)value>g_unsigned_max(bits))bad=1;}
    else if((__int128)value<g_signed_min(bits)||(__int128)value>g_signed_max(bits))bad=1;
    if(bad)g_cast_float_fail("out of range",v,f32,bits,uns,file,line);
    if((double)value!=v)g_cast_float_fail("changes the value",v,f32,bits,uns,file,line);
    return (uint64_t)value;
}
#endif
static GS_INLINE unsigned char *g_nullable_address(GRef r) { if(!r)return NULL;return g_ptr(r); }
static GS_INLINE double g_float_literal(uint64_t bits) { double v; memcpy(&v,&bits,sizeof v); return v; }
static GS_INLINE int64_t g_clz(uint64_t x) { if(!x) return 64; return __builtin_clzll(x); }
static GS_INLINE int64_t g_ctz(uint64_t x) { if(!x) return 64; return __builtin_ctzll(x); }
static GS_INLINE int64_t g_popcount(uint64_t x) { return __builtin_popcountll(x); }
static GS_INLINE uint32_t g_rotl32(uint32_t x,int64_t n) { uint32_t k=(uint32_t)n&31; return (x<<k)|(x>>((-k)&31)); }
static GS_INLINE uint32_t g_rotr32(uint32_t x,int64_t n) { uint32_t k=(uint32_t)n&31; return (x>>k)|(x<<((-k)&31)); }
static GS_INLINE uint64_t g_rotl64(uint64_t x,int64_t n) { uint32_t k=(uint32_t)n&63; return (x<<k)|(x>>((-k)&63)); }
static GS_INLINE uint64_t g_rotr64(uint64_t x,int64_t n) { uint32_t k=(uint32_t)n&63; return (x>>k)|(x<<((-k)&63)); }
static GS_INLINE uint16_t g_byte_swap16(uint16_t x) { return __builtin_bswap16(x); }
static GS_INLINE uint32_t g_byte_swap32(uint32_t x) { return __builtin_bswap32(x); }
static GS_INLINE uint64_t g_byte_swap64(uint64_t x) { return __builtin_bswap64(x); }
static GS_INLINE uint64_t g_mul_hi(uint64_t a,uint64_t b) {
#if defined(__SIZEOF_INT128__)
    return (uint64_t)(((unsigned __int128)a*(unsigned __int128)b)>>64);
#else
    uint64_t a0=a&0xFFFFFFFF,a1=a>>32,b0=b&0xFFFFFFFF,b1=b>>32;
    uint64_t p00=a0*b0,p01=a0*b1,p10=a1*b0;
    uint64_t mid=(p00>>32)+(p01&0xFFFFFFFF)+(p10&0xFFFFFFFF);
    return a1*b1+(p01>>32)+(p10>>32)+(mid>>32);
#endif
}
static GS_INLINE uint64_t g_mul_wide(uint64_t a,uint64_t b,GRef lo) {
    uint64_t lv,hi;
#if (defined(__clang__) || (defined(__GNUC__) && __GNUC__>=14)) && defined(__SIZEOF_INT128__)
    unsigned __int128 prod=(unsigned __int128)a*b;
    lv=(uint64_t)prod; hi=(uint64_t)(prod>>64);
#elif defined(_MSC_VER) && _MSC_VER>=1920 && defined(_M_X64)
    lv=_umul128(a,b,&hi);
#else
    lv=a*b; hi=g_mul_hi(a,b);
#endif
    memcpy(g_address(lo),&lv,8);
    return hi;
}
#if defined(__has_builtin) && !defined(__TINYC__)
#if __has_builtin(__builtin_addcll) && __has_builtin(__builtin_subcll)
#define G_ADDC_BUILTIN 1
#endif
#endif
#if !defined(G_ADDC_BUILTIN) && defined(_MSC_VER) && !defined(__clang__) && defined(_M_X64)
#include <intrin.h>
#define G_ADDC_MSVC 1
#endif
static GS_INLINE uint64_t g_add_carry(uint64_t a,uint64_t b,uint64_t c,GRef k) {
    c=c!=0;
    uint64_t s,kv;
#if defined(G_ADDC_BUILTIN)
    unsigned long long co;
    s=__builtin_addcll(a,b,c,&co); kv=(uint64_t)co;
#elif defined(G_ADDC_MSVC)
    unsigned long long sv;
    kv=(uint64_t)_addcarry_u64((unsigned char)c,a,b,&sv); s=(uint64_t)sv;
#else
    uint64_t ab=a+b; s=ab+c; kv=(uint64_t)(ab<a)|(uint64_t)(s<ab);
#endif
    memcpy(g_address(k),&kv,8);
    return s;
}
static GS_INLINE uint64_t g_sub_borrow(uint64_t a,uint64_t b,uint64_t c,GRef k) {
    c=c!=0;
    uint64_t d,kv;
#if defined(G_ADDC_BUILTIN)
    unsigned long long bo;
    d=__builtin_subcll(a,b,c,&bo); kv=(uint64_t)bo;
#elif defined(G_ADDC_MSVC)
    unsigned long long dv;
    kv=(uint64_t)_subborrow_u64((unsigned char)c,a,b,&dv); d=(uint64_t)dv;
#else
    uint64_t ab=a-b; kv=(uint64_t)(a<b)|(uint64_t)(ab<c); d=ab-c;
#endif
    memcpy(g_address(k),&kv,8);
    return d;
}
static GS_INLINE float g_f32_from_bits(uint32_t u) { float f; memcpy(&f,&u,4); return f; }
static GS_INLINE double g_f64_from_bits(uint64_t u) { double f; memcpy(&f,&u,8); return f; }
static GS_INLINE uint32_t g_f32_to_bits(float f) { uint32_t u; memcpy(&u,&f,4); return u; }
static GS_INLINE uint64_t g_f64_to_bits(double f) { uint64_t u; memcpy(&u,&f,8); return u; }
#ifdef GS_NEED_DLOPEN
#ifdef _WIN32
static void *g_external(const char *library,const char *name) {
    void *p=NULL;
    if(!library || !strcmp(library,"libc.so.6")) {
        HMODULE h=GetModuleHandleA(NULL); if(h) p=(void *)GetProcAddress(h,name);
        if(!p) { h=GetModuleHandleA("ucrtbase.dll"); if(!h) h=LoadLibraryA("ucrtbase.dll"); if(h) p=(void *)GetProcAddress(h,name); }
        if(!p) { h=GetModuleHandleA("msvcrt.dll"); if(!h) h=LoadLibraryA("msvcrt.dll"); if(h) p=(void *)GetProcAddress(h,name); }
    } else {
        HMODULE h=LoadLibraryA(library);
        if(!h) { char msg[512]; snprintf(msg,sizeof msg,"cannot load %s: Windows error %lu",library,(unsigned long)GetLastError()); g_panic(msg); }
        p=(void *)GetProcAddress(h,name);
    }
    if(!p) { char msg[512]; snprintf(msg,sizeof msg,"undefined symbol: %s",name); g_panic(msg); }
    return p;
}
#else
#if defined(__GLIBC__)
#include <gnu/lib-names.h>
#endif
static void *g_external(const char *library,const char *name) { void *handle=RTLD_DEFAULT;
#ifdef __APPLE__
    if(library && strcmp(library,"libc.so.6")!=0) { handle=dlopen(library,RTLD_NOW|RTLD_LOCAL); if(!handle) g_panic(dlerror()); }
#else
    if(library) { handle=dlopen(library,RTLD_NOW|RTLD_LOCAL); if(!handle) g_panic(dlerror()); }
#endif
    void *p=dlsym(handle,name); if(p) return p;
    char message[512]; const char *error=dlerror(); snprintf(message,sizeof message,"%s",error?error:"undefined symbol");
#if defined(__GLIBC__) && defined(LIBM_SO)
    /* Linkers that default to --as-needed drop -lm when no call reaches it directly. */
    if(!library) { void *math=dlopen(LIBM_SO,RTLD_NOW|RTLD_GLOBAL); if(math) p=dlsym(math,name); }
#endif
    if(!p) g_panic(message); return p; }
#endif
#endif
#ifdef __USER_LABEL_PREFIX__
#define G_ASM_STR2(x) #x
#define G_ASM_STR(x) G_ASM_STR2(x)
#define G_ASM_SYM(n) G_ASM_STR(__USER_LABEL_PREFIX__) n
#elif defined(__APPLE__)
#define G_ASM_SYM(n) "_" n
#else
#define G_ASM_SYM(n) n
#endif
typedef struct { void *data; int64_t len; } GForeignSlice;
static GS_INLINE GForeignSlice g_foreign_slice(GSlice s) { GForeignSlice r={g_address(s.base),s.len}; return r; }
static GS_INLINE int g_trim_memory(void) {
    for (GPoolBuffer *buffer=g_pool_buffers; buffer; buffer=buffer->next)
        g_pool_buffer_trim(buffer);
    return gs_trim_memory();
}
static GS_INLINE int g_os_write_file(GSlice p,GSlice d) { return g_os_write_mode(p,d,"wb"); }
static GS_INLINE int g_os_append_file(GSlice p,GSlice d) { return g_os_write_mode(p,d,"ab"); }
static GS_INLINE int g_os_file_exists(GSlice p) { return g_os_kind(p)==1; }
static GS_INLINE int g_os_is_dir(GSlice p) { return g_os_kind(p)==2; }
static GS_INLINE int g_os_remove_file(GSlice p) { return g_os_path_op(p,0); }
static GS_INLINE int g_os_remove_dir(GSlice p) { return g_os_path_op(p,1); }
static GS_INLINE int g_os_make_dir(GSlice p) { return g_os_path_op(p,2); }
static GS_INLINE void g_os_write_stdout(GSlice s) { fwrite(g_address(s.base),1,(size_t)s.len,stdout); }
static GS_INLINE void g_os_write_stderr(GSlice s) { fwrite(g_address(s.base),1,(size_t)s.len,stderr); }
static GS_INLINE void g_os_flush_stdout(void) { fflush(stdout); }
static GS_INLINE int64_t g_os_arg_count(void) { return g_argc; }
static GS_INLINE int64_t g_os_time_ns(void) { return g_os_time(0); }
static GS_INLINE int64_t g_os_clock_ns(void) { return g_os_time(1); }
#define g_os_list_dir g_os_list
#define g_os_getenv g_os_env
#define g_os_write_file_atomic g_os_write_atomic
#define g_os_rename_file g_os_rename
#define g_os_read_line g_os_line
#define g_os_read_stdin g_os_stdin
#define g_os_resource_dir g_os_resource
#define g_os_sleep_ms g_os_sleep
#define g_os_random_u64 g_os_random
#if !defined(GS_SEPARATE_RUNTIME) && !defined(G_EMBEDDED_STORAGE)
#include "storage_runtime.h"
#endif
