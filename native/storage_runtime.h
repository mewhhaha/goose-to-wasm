/* Cold, OS, and slow-path native storage runtime implementations.
   Compiled once into G_RUNTIME_UNIT (with GS_API = extern) for split and
   separate-runtime builds, or static in single-TU / standalone builds. */
#ifndef G_STORAGE_RUNTIME_DEFINED
#define G_STORAGE_RUNTIME_DEFINED 1
#ifndef _WIN32
#ifndef _GNU_SOURCE
#define _GNU_SOURCE 1
#endif
#endif
#include <stddef.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <limits.h>
#include <time.h>
#include <errno.h>
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#ifndef WC_ERR_INVALID_CHARS
#define WC_ERR_INVALID_CHARS 0x80
#endif
#else
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <dirent.h>
#include <pthread.h>
#ifdef __linux__
#include <sys/resource.h>
#endif
#ifdef __APPLE__
#include <mach-o/dyld.h>
#include <sys/random.h>
#endif
#endif

#ifndef G_EMBEDDED_STORAGE
#include "copy.h"
#endif
#ifndef G_STORAGE_CORE_TYPES
#define G_STORAGE_CORE_TYPES 1
typedef unsigned char *GRef;
typedef struct GRegion { gs_stack stack; unsigned char *base; size_t usable; int64_t capacity, width; unsigned char *entry; uint64_t keep_gen; uint64_t high_water; struct GRegion *freelist; int64_t free_count,free_mode; struct GPoolBuffer *pool_buffer; } GRegion;
typedef struct { GRef base; int64_t len; } GSlice;
typedef struct { unsigned char *data; int64_t len; GRegion *region; } GArray;
typedef struct GPublication { struct GPublication *parent;GRef source,target; } GPublication;
#endif

#ifdef G_RUNTIME_UNIT
int g_argc;
char **g_argv;
unsigned char g_empty_byte;
#endif

GS_API void g_raise_main_stack(void) {
#ifdef __linux__
    struct rlimit bounds;
    if (!getrlimit(RLIMIT_STACK, &bounds)) {
        rlim_t requested = (rlim_t)64 << 20;
        if (bounds.rlim_max < requested) requested = bounds.rlim_max;
        if (bounds.rlim_cur < requested) {
            bounds.rlim_cur = requested;
            (void)setrlimit(RLIMIT_STACK, &bounds);
        }
    }
#endif
}

GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_panic(const char *message) {
    gs_abort_msg((const uint8_t*)message,(int64_t)strlen(message),"<native>",0);
}

GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_panic_at(const char *message,const char *file,int line) {
    gs_abort_msg((const uint8_t*)message,(int64_t)strlen(message),file,line);
}

GS_API GS_NOINLINE __attribute__((cold)) uintptr_t g_stack_check_low(void) {
#if defined(_WIN32)
    MEMORY_BASIC_INFORMATION mbi;
    if(!VirtualQuery(&mbi,&mbi,sizeof mbi)) gs_panic("cannot inspect native stack");
    return (uintptr_t)mbi.AllocationBase;
#elif defined(__APPLE__)
    pthread_t self=pthread_self();
    void *top=pthread_get_stackaddr_np(self);
    size_t bytes=pthread_get_stacksize_np(self);
    if(!top || !bytes) gs_panic("cannot inspect native stack");
    return (uintptr_t)top-bytes;
#else
    pthread_attr_t attributes;void *base;size_t bytes;
    if(pthread_getattr_np(pthread_self(),&attributes)) gs_panic("cannot inspect native stack");
    int status=pthread_attr_getstack(&attributes,&base,&bytes);pthread_attr_destroy(&attributes);
    if(status) gs_panic("cannot inspect native stack");
    return (uintptr_t)base;
#endif
}

GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_index_fail(int64_t index,int64_t length,const char *file,int line) {
    if(!file)file="<native>";gs_idxfail(index,length,file,line);
}

GS_API void *g_private_alloc(size_t count, size_t width) {
    if (width && count > (SIZE_MAX - 127 - sizeof(void *)) / width) return NULL;
    size_t size = count * width;
    if (size > SIZE_MAX - 254 - sizeof(void *)) return NULL;
    void *raw = calloc(1, ((size + 127) & ~(size_t)127) + 127 + sizeof(void *));
    if (!raw) return NULL;
    uintptr_t base = ((uintptr_t)raw + sizeof(void *) + 127) & ~(size_t)127;
    ((void **)base)[-1] = raw;
    return (void *)base;
}

GS_API void g_private_free(void *p) { if (p) free(((void **)p)[-1]); }

GS_API GS_NOINLINE void g_region_map(GRegion *region) {
    region->stack.top=gs_reserve_region(&region->stack);region->base=region->stack.top;
    region->usable=gs_regions[gs_nregions-1].usable;
}

GS_API GS_NOINLINE __attribute__((cold)) void g_header_changed_slow(GRef address, GPublication *top) {
    for(;;) {
        GPublication *link=top;
        while(link && link->source!=address)link=link->parent;
        if(!link)return;
        memcpy(link->target,address,sizeof(GArray));address=link->target;
    }
}

static GS_INLINE unsigned char *g_rt_addr(GRef ref) {
    if(__builtin_expect(!ref,0))g_panic("null reference");
    return ref;
}
static GS_INLINE uint64_t g_rt_read_len(const void *p,int n) { uint64_t v=0; memcpy(&v,p,n); return v; }
static GS_INLINE void g_rt_write_len(void *p,int n,uint64_t v) { memcpy(p,&v,n); }
static GS_INLINE int64_t g_rt_len_ptr(const unsigned char *p,int kind,int64_t fixed,int prefix) {
    if(kind==3 || kind==4) { int64_t len; memcpy(&len,p+offsetof(GArray,len),sizeof len); return len; }
    if(kind==5) { int64_t len; memcpy(&len,p+offsetof(GSlice,len),sizeof len); return len; }
    if(kind==0) return fixed;
    if(kind==2 && fixed<0)return (int64_t)g_rt_read_len(p+4,4);
    if(kind==2) return (int64_t)g_rt_read_len(p,prefix);
    uint64_t count;if(prefix)count=g_rt_read_len(p,prefix);else count=gs_uleb_read(p);
    if(__builtin_expect(count>INT64_MAX,0))g_panic("array length exceeds native range");return (int64_t)count;
}
static GS_INLINE int64_t g_rt_len(GRef r,int kind,int64_t fixed,int prefix) {
    if(kind==0) return fixed;
    return g_rt_len_ptr(g_rt_addr(r),kind,fixed,prefix);
}
static GS_INLINE int64_t g_rt_cap(GRef r,int kind,int64_t fixed) {
    if(kind==2 && fixed<0)return (int64_t)g_rt_read_len(g_rt_addr(r),4);
    if(kind==0) return fixed;
    if(kind==2 && fixed>=0) return fixed;
    GRegion *reg; memcpy(&reg,g_rt_addr(r)+offsetof(GArray,region),sizeof reg);if(!reg)return 0;return reg->capacity;
}
static GS_INLINE GRef g_rt_element(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t index,int allow_end) {
    unsigned char *p=g_rt_addr(r);
    if(kind==3 || kind==4) {
        int64_t len; memcpy(&len,p+offsetof(GArray,len),sizeof len);
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,NULL,0);
        unsigned char *data; memcpy(&data,p+offsetof(GArray,data),sizeof data);
        if(!width) return data?data:&g_empty_byte;
        if(allow_end && !data) return &g_empty_byte;
        return data+(uint64_t)index*(uint64_t)width;
    }
    if(kind==5) {
        int64_t len; memcpy(&len,p+offsetof(GSlice,len),sizeof len);
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,NULL,0);
        GRef base; memcpy(&base,p+offsetof(GSlice,base),sizeof base);
        return base+(uint64_t)index*(uint64_t)width;
    }
    if(kind==0) {
        if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)fixed):((uint64_t)index>=(uint64_t)fixed),0)) g_index_fail(index,fixed,NULL,0);
        return p+(uint64_t)index*(uint64_t)width;
    }
    int64_t len=g_rt_len_ptr(p,kind,fixed,prefix);
    if(__builtin_expect(allow_end?((uint64_t)index>(uint64_t)len):((uint64_t)index>=(uint64_t)len),0)) g_index_fail(index,len,NULL,0);
    int64_t bytes=prefix;
    if(kind==1 && !bytes)bytes=gs_uleb_size(p);
    if(kind==2 && fixed<0)bytes=8;
    if(__builtin_expect(width && index>(INT64_MAX-bytes)/width,0))g_panic("array offset overflow");
    return p+(uint64_t)bytes+(uint64_t)index*(uint64_t)width;
}
static GS_INLINE void g_rt_hdr_changed(GRef address, GPublication *top) {
    if(__builtin_expect(!top,1))return;
    g_header_changed_slow(address, top);
}
GS_API GS_NOINLINE void g_array_place_impl(GRef r, GPublication *top) {
    GArray a;memcpy(&a,g_rt_addr(r),sizeof a);
    if(!a.region->base) { g_region_map(a.region);a.region->entry=a.region->base; }
    a.data=a.region->base;memcpy(g_rt_addr(r),&a,sizeof a);g_rt_hdr_changed(r, top);
}
static void g_rt_reserve(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t count, GPublication *top);
GS_API GS_NOINLINE __attribute__((cold)) void g_reserve_outside(GRef r,int64_t width,int64_t count, GPublication *top) {
    GArray a;memcpy(&a,g_rt_addr(r),sizeof a);
    if(a.data!=&g_empty_byte)g_panic("data stack overflow");
    if(!a.region->base && (!count || !width)) {
        if(count>a.region->capacity)a.region->capacity=count;
        a.region->width=width;return;
    }
    g_array_place_impl(r, top);g_rt_reserve(r,3,-1,0,width,count, top);
}
static void g_rt_reserve(GRef r,int kind,int64_t fixed,int prefix,int64_t width,int64_t count, GPublication *top) {
    if(count<0 || (width && count>INT64_MAX/width)) g_panic("invalid capacity");
    if(kind==2) { if(count>g_rt_cap(r,kind,fixed)) g_panic("limited array capacity exceeded"); return; }
    if(kind!=3 && kind!=4) g_panic("array cannot grow");
    GArray a; memcpy(&a,g_rt_addr(r),sizeof a);
    if(!a.region)g_panic("array has no receiving region");
    uint64_t bytes=(uint64_t)count*(uint64_t)width;
    size_t offset=(size_t)((uintptr_t)a.data-(uintptr_t)a.region->base);
    if(bytes>a.region->usable || offset>a.region->usable-bytes) { g_reserve_outside(r,width,count,top);return; }
    if(count>a.region->capacity)a.region->capacity=count;
    a.region->width=width;
    a.region->stack.top=a.data+(size_t)a.region->capacity*(size_t)width;
#if !defined(GS_NO_HIGH_WATER)
    uint64_t used=(uint64_t)(a.region->stack.top-a.region->base);
    if(used>a.region->high_water)a.region->high_water=used;
#endif
}
static void g_rt_set_len(GRef r,int kind,int64_t fixed,int prefix,int64_t count, GPublication *top) {
    if(kind==2 && fixed<0){if(__builtin_expect(count<0 || count>g_rt_cap(r,kind,fixed),0))g_panic("limited array capacity exceeded");g_rt_write_len(g_rt_addr(r)+4,4,(uint64_t)count);}
    else if(kind==2 && fixed>=0) g_rt_write_len(g_rt_addr(r),prefix,(uint64_t)count);
    else {
        unsigned char *hp=g_rt_addr(r);
        memcpy(hp+offsetof(GArray,len),&count,sizeof count);
        if(kind==3 || kind==4) {
            GRegion *reg; unsigned char *data;
            memcpy(&reg,hp+offsetof(GArray,region),sizeof reg);
            memcpy(&data,hp+offsetof(GArray,data),sizeof data);
            if(reg && data!=&g_empty_byte)reg->stack.top=data+(size_t)count*(size_t)reg->width;
        }
        g_rt_hdr_changed(r, top);
    }
}

GS_API GS_NOINLINE __attribute__((cold)) GRef g_push_slot_slow(GRef r,int kind,int64_t fixed,int prefix,int64_t width, GPublication *top) {
    int64_t n=g_rt_len(r,kind,fixed,prefix);if(n==INT64_MAX)g_panic("array length overflow");g_rt_reserve(r,kind,fixed,prefix,width,n+1,top);
    g_rt_set_len(r,kind,fixed,prefix,n+1,top); return g_rt_element(r,kind,fixed,prefix,width,n,0);
}

GS_API GS_NOINLINE __attribute__((cold)) GRef g_push_slow(GRef r,int kind,int64_t fixed,int prefix,int64_t width,const void *v, GPublication *top) {
    int64_t n=g_rt_len(r,kind,fixed,prefix);if(n==INT64_MAX)g_panic("array length overflow");g_rt_reserve(r,kind,fixed,prefix,width,n+1,top);
    g_rt_set_len(r,kind,fixed,prefix,n+1,top); GRef dst=g_rt_element(r,kind,fixed,prefix,width,n,0);
    if(width)g_copy_bytes(g_rt_addr(dst),v,(size_t)width); return dst;
}

GS_API GS_NOINLINE __attribute__((cold)) void g_append_fixed_slow(GRef dst,int kind,int64_t fixed,int prefix,int64_t width,GRef src,int skind,int64_t sfixed,int sprefix, GPublication *top) {
    int64_t count=g_rt_len(src,skind,sfixed,sprefix);
    int64_t old=g_rt_len(dst,kind,fixed,prefix);
    if(count<0 || count>INT64_MAX-old)g_panic("array length overflow");
    g_rt_reserve(dst,kind,fixed,prefix,width,old+count,top);
    if(count && width)g_move_bytes(g_rt_addr(g_rt_element(dst,kind,fixed,prefix,width,old,1)),g_rt_addr(g_rt_element(src,skind,sfixed,sprefix,width,0,1)),(size_t)count*(size_t)width);
    g_rt_set_len(dst,kind,fixed,prefix,old+count,top);
}

GS_API GS_NOINLINE __attribute__((cold)) void g_append_slice_slow(GRef dst,int kind,int64_t width,GSlice src, GPublication *top) {
    g_append_fixed_slow(dst,kind,-1,0,width,(GRef)&src,5,-1,0,top);
}

GS_API void g_append_bytes_impl(GRef r,int kind,int64_t fixed,int prefix,const void *data,int64_t count, GPublication *top) {
    int64_t old=g_rt_len(r,kind,fixed,prefix);
    if(count<0 || count>INT64_MAX-old)g_panic("array length overflow");
    if(kind==2 && count>g_rt_cap(r,kind,fixed)-old)g_panic("limited array capacity exceeded");
    g_rt_reserve(r,kind,fixed,prefix,1,old+count,top);
    if(count)g_move_bytes(g_rt_addr(g_rt_element(r,kind,fixed,prefix,1,old,1)),data,(size_t)count);
    g_rt_set_len(r,kind,fixed,prefix,old+count,top);
}

GS_API GS_NOINLINE __attribute__((cold)) void g_bytes_slow(GArray *out,const void *p,int64_t n, GPublication *top) {
    GRef r=(GRef)out; g_rt_reserve(r,3,-1,0,1,out->len+n,top);
    g_move_bytes(out->data+out->len,p,(size_t)n); out->len+=n;
}

static GS_INLINE void g_rt_bytes(GArray *out,const void *p,int64_t n) {
    if(__builtin_expect(n<=0,0)) return;
    GRegion *reg=out->region;
    if(__builtin_expect(reg!=NULL,1)) {
        unsigned char *dst=out->data+(size_t)out->len;
        size_t avail=reg->usable;
        size_t used=(size_t)((uintptr_t)dst-(uintptr_t)reg->base);
        if(__builtin_expect((uint64_t)n<=(uint64_t)avail && used<=avail-(size_t)n,1)) {
            g_move_bytes(dst,p,(size_t)n);
            int64_t next=out->len+n;
            out->len=next;
            if(next>reg->capacity)reg->capacity=next;
            reg->width=1;
            reg->stack.top=dst+(size_t)n;
#if !defined(GS_NO_HIGH_WATER)
            uint64_t nused=(uint64_t)(reg->stack.top-reg->base);
            if(nused>reg->high_water)reg->high_water=nused;
#endif
            return;
        }
    }
    g_bytes_slow(out,p,n,NULL);
}

GS_API double g_mul_add(double x,double y,double z) { volatile double product=x*y;return product+z; }
GS_API float g_mul_addf(float x,float y,float z) { volatile float product=x*y;return product+z; }
GS_API int64_t g_find_any(GSlice s,GRef set) { return s.len<=0?-1:gs_scan_any((const uint8_t*)g_rt_addr(s.base),s.len,g_rt_addr(set)); }
GS_API int64_t g_find_pair(GSlice s,GRef a,int64_t d,GRef b) { return (d<0 || d>=s.len)?-1:gs_scan_pair((const uint8_t*)g_rt_addr(s.base),s.len,g_rt_addr(a),d,g_rt_addr(b)); }
GS_API uint64_t g_float_wrap(double a) { if(a!=a || !isfinite(a))return 0;int negative=a<0;double magnitude=fmod(trunc(fabs(a)),18446744073709551616.0);uint64_t bits;if(magnitude>=9223372036854775808.0) bits=((uint64_t)(magnitude-9223372036854775808.0))+(UINT64_C(1)<<63);else bits=(uint64_t)magnitude;if(negative) bits=0-bits;return bits; }

GS_API int64_t g_f64_digits(double x,GSlice out,GRef point) {
    if(x!=x||isinf(x)||x==0)return 0;
    uint64_t b; memcpy(&b,&x,8); int e=(int)(b>>52)&0x7FF; uint64_t f=b&(((uint64_t)1<<52)-1);
    char d[20]; int k,n=gs_float_digits(e?f|(uint64_t)1<<52:f,(e?e-1:0)-1074,53,-1074,d,&k);
    if(n>out.len)n=(int)out.len; if(n>0)g_copy_bytes(g_rt_addr(out.base),d,(size_t)n);
    int64_t p=k; memcpy(g_rt_addr(point),&p,8); return n;
}

GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_debug_fail(const char *file,int line,const char *format,...) {
    char buffer[512];va_list args;va_start(args,format);
    int count=vsnprintf(buffer,sizeof buffer,format,args);va_end(args);
    if(count<0)gs_panic("cannot format native runtime error");
    if((size_t)count<sizeof buffer)gs_abort_msg((const uint8_t*)buffer,count,file,line);
    char *message=(char*)malloc((size_t)count+1);
    if(!message)gs_panic("out of memory");
    va_start(args,format);vsnprintf(message,(size_t)count+1,format,args);va_end(args);
    gs_abort_msg((const uint8_t*)message,count,file,line);
}

GS_API GS_NORETURN GS_NOINLINE __attribute__((cold)) void g_abort_value(GArray message,const char *file,int line) {
    gs_abort_msg(message.data,message.len,file,line);
}

static int g_rt_sort_names(const void *a,const void *b) { return strcmp(*(const char *const *)a,*(const char *const *)b); }

#ifdef _WIN32
static int g_rt_wpath(GSlice p,wchar_t *buf) {
    if(p.len<0 || p.len>=4096) return -1;
    const char *src=p.len?(const char*)g_rt_addr(p.base):"";
    if(p.len && memchr(src,0,(size_t)p.len)) return -1;
    int n=0;
    if(p.len) { n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,src,(int)p.len,buf,4095); if(n<=0) return -1; }
    buf[n]=0; return n;
}
static int g_rt_wappend(GArray *a,const wchar_t *w,int n) {
    if(n<=0) return 1;
    int k=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,w,n,NULL,0,NULL,NULL);
    if(k<=0) return 0;
    char *s=(char*)malloc((size_t)k); if(!s) gs_panic("out of memory");
    int ok=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,w,n,s,k,NULL,NULL)==k;
    if(ok) g_rt_bytes(a,s,(int64_t)k);
    free(s); return ok;
}
GS_API int g_os_read_file(GSlice path,GRef out) { wchar_t w[4096]; if(g_rt_wpath(path,w)<0) return 0; FILE *f=_wfopen(w,L"rb"); if(!f) return 0; GArray a; memcpy(&a,g_rt_addr(out),sizeof a); unsigned char b[16384]; size_t n; while((n=fread(b,1,sizeof b,f))) g_rt_bytes(&a,b,(int64_t)n); int ok=!ferror(f); fclose(f); memcpy(g_rt_addr(out),&a,sizeof a); return ok; }
GS_API int g_os_write_mode(GSlice path,GSlice data,const char *mode) { wchar_t w[4096]; if(g_rt_wpath(path,w)<0) return 0; FILE *f=_wfopen(w,(mode&&mode[0]=='a')?L"ab":L"wb"); if(!f) return 0; int ok=fwrite(g_rt_addr(data.base),1,(size_t)data.len,f)==(size_t)data.len; return fclose(f)==0 && ok; }
GS_API int g_os_write_atomic(GSlice path,GSlice data) {
    wchar_t w[4096],tmp[4160]; if(g_rt_wpath(path,w)<=0) return 0;
    static volatile LONG64 g_tmp_seq;
    unsigned long long seq=(unsigned long long)InterlockedIncrement64(&g_tmp_seq);
    int n=swprintf(tmp,4160,L"%ls.tmp-%lu-%llu",w,(unsigned long)GetCurrentProcessId(),seq);
    if(n<=0 || n>=4160) return 0;
    FILE *f=_wfopen(tmp,L"wb"); if(!f) return 0;
    int ok=fwrite(g_rt_addr(data.base),1,(size_t)data.len,f)==(size_t)data.len;
    if(fflush(f)) ok=0;
    if(fclose(f)) ok=0;
    if(ok) {
        ok=0;
        for(DWORD wait=0;;wait=wait?wait*2:1) {
            if(MoveFileExW(tmp,w,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)) { ok=1; break; }
            DWORD e=GetLastError(),a=GetFileAttributesW(w);
            if((e!=ERROR_ACCESS_DENIED && e!=ERROR_SHARING_VIOLATION) || wait>512 ||
               (a!=INVALID_FILE_ATTRIBUTES && (a&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_READONLY)))) break;
            Sleep(wait);
        }
    }
    if(!ok) DeleteFileW(tmp);
    return ok;
}
GS_API int g_os_kind(GSlice path) { wchar_t w[4096]; if(g_rt_wpath(path,w)<0) return 0; DWORD a=GetFileAttributesW(w); if(a==INVALID_FILE_ATTRIBUTES) return 0; return (a&FILE_ATTRIBUTE_DIRECTORY)?2:1; }
static void g_rt_stdin_binary(void) { static int done; if(!done) { done=1; _setmode(_fileno(stdin),_O_BINARY); } }
GS_API int g_os_line(GRef out) { g_rt_stdin_binary(); GArray a; memcpy(&a,g_rt_addr(out),sizeof a); int64_t start=a.len; int c; int any=0; while((c=fgetc(stdin))!=EOF) { any=1; if(c==10) break; unsigned char b=(unsigned char)c; g_rt_bytes(&a,&b,1); } if(c==10 && a.len>start && a.data[a.len-1]==13) a.len--; memcpy(g_rt_addr(out),&a,sizeof a); return any; }
GS_API void g_os_stdin(GRef out) { g_rt_stdin_binary(); GArray a; memcpy(&a,g_rt_addr(out),sizeof a); unsigned char b[16384]; size_t n; while((n=fread(b,1,sizeof b,stdin))) g_rt_bytes(&a,b,(int64_t)n); memcpy(g_rt_addr(out),&a,sizeof a); }
GS_API void g_os_arg(int64_t i,GRef out) {
    if(i<0 || i>=g_argc) return;
    GArray a; memcpy(&a,g_rt_addr(out),sizeof a);
    const char *arg=g_argv[i];
    int wn=MultiByteToWideChar(CP_ACP,0,arg,-1,NULL,0);
    wchar_t *w=wn>0?(wchar_t*)malloc((size_t)wn*sizeof *w):NULL;
    int ok=w && MultiByteToWideChar(CP_ACP,0,arg,-1,w,wn)==wn && g_rt_wappend(&a,w,wn-1);
    free(w);
    if(!ok) g_rt_bytes(&a,arg,(int64_t)strlen(arg));
    memcpy(g_rt_addr(out),&a,sizeof a);
}
GS_API int g_os_env(GSlice name,GRef out) {
    wchar_t nm[4096]; if(g_rt_wpath(name,nm)<0) return 0;
    wchar_t small[512],*v=small; DWORD cap=512,len;
    for(;;) {
        SetLastError(0); len=GetEnvironmentVariableW(nm,v,cap);
        if(len<cap) break;
        if(v!=small) free(v);
        cap=len; v=(wchar_t*)malloc((size_t)cap*sizeof *v); if(!v) return 0;
    }
    int ok=len>0 || GetLastError()!=ERROR_ENVVAR_NOT_FOUND;
    if(ok) { GArray a; memcpy(&a,g_rt_addr(out),sizeof a); ok=g_rt_wappend(&a,v,(int)len); memcpy(g_rt_addr(out),&a,sizeof a); }
    if(v!=small) free(v);
    return ok?1:0;
}
GS_API int64_t g_os_time(int monotonic) {
    if(monotonic) { LARGE_INTEGER f,c; if(!QueryPerformanceFrequency(&f) || !QueryPerformanceCounter(&c)) return 0; return (int64_t)((double)c.QuadPart*(1000000000.0/(double)f.QuadPart)); }
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    uint64_t t=((uint64_t)ft.dwHighDateTime<<32)|ft.dwLowDateTime;
    return (int64_t)(t-116444736000000000ULL)*100;
}
GS_API void g_os_sleep(int64_t ms) { if(ms<=0) return; while(ms>0) { DWORD part=ms>0x7fffffff?0x7fffffff:(DWORD)ms; Sleep(part); ms-=part; } }
GS_API uint64_t g_os_random(void) {
    static volatile LONG64 g_rng_seq;
    uint64_t n=(uint64_t)g_os_time(0)^(uint64_t)g_os_time(1)^(uint64_t)GetCurrentProcessId()^(uint64_t)(uintptr_t)&n^(uint64_t)InterlockedIncrement64(&g_rng_seq);
    n+=UINT64_C(0x9e3779b97f4a7c15); n^=n>>30; n*=UINT64_C(0xbf58476d1ce4e5b9); n^=n>>27; n*=UINT64_C(0x94d049bb133111eb); return n^(n>>31);
}
GS_API int g_os_list(GSlice path,GRef out) {
    wchar_t pat[4100]; int len=g_rt_wpath(path,pat); if(len<=0) return 0;
    if(pat[len-1]!=L'/' && pat[len-1]!=L'\\' && pat[len-1]!=L':') pat[len++]=L'\\';
    pat[len++]=L'*'; pat[len]=0;
    WIN32_FIND_DATAW e; HANDLE h=FindFirstFileW(pat,&e);
    if(h==INVALID_HANDLE_VALUE) return GetLastError()==ERROR_FILE_NOT_FOUND && g_os_kind(path)==2;
    char **names=NULL; size_t n=0,cap=0;
    do {
        if((e.cFileName[0]==L'.' && (!e.cFileName[1] || (e.cFileName[1]==L'.' && !e.cFileName[2])))) continue;
        int k=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,e.cFileName,-1,NULL,0,NULL,NULL);
        if(k<=1) continue;
        char *u=(char*)malloc((size_t)k); if(!u) gs_panic("out of memory");
        if(WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,e.cFileName,-1,u,k,NULL,NULL)!=k || strchr(u,10)) { free(u); continue; }
        if(n==cap) { cap=cap*2+16; names=realloc(names,cap*sizeof *names); if(!names) gs_panic("out of memory"); }
        names[n++]=u;
    } while(FindNextFileW(h,&e));
    FindClose(h);
    qsort(names,n,sizeof *names,g_rt_sort_names);
    GArray a; memcpy(&a,g_rt_addr(out),sizeof a);
    for(size_t i=0;i<n;i++) { g_rt_bytes(&a,names[i],(int64_t)strlen(names[i])); g_rt_bytes(&a,"\n",1); free(names[i]); }
    free(names); memcpy(g_rt_addr(out),&a,sizeof a); return 1;
}
GS_API int g_os_path_op(GSlice path,int op) { wchar_t w[4096]; if(g_rt_wpath(path,w)<0) return 0; if(op==0) return DeleteFileW(w)!=0; if(op==1) return RemoveDirectoryW(w)!=0; if(CreateDirectoryW(w,NULL)) return 1; return g_os_kind(path)==2; }
GS_API int g_os_rename(GSlice from,GSlice to) { wchar_t a[4096],b[4096]; if(g_rt_wpath(from,a)<0 || g_rt_wpath(to,b)<0) return 0; return MoveFileExW(a,b,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)!=0; }
GS_API int64_t g_os_realpath(GSlice path,GSlice out) { (void)path; (void)out; return -1; }
GS_API int g_os_resource(GRef out) { wchar_t path[4096]; DWORD n=GetModuleFileNameW(NULL,path,4096); if(!n || n>=4096) return 0; while(n>0 && path[n-1]!=92 && path[n-1]!='/') n--; if(!n) return 0; GArray a; memcpy(&a,g_rt_addr(out),sizeof a); int ok=g_rt_wappend(&a,path,(int)n); memcpy(g_rt_addr(out),&a,sizeof a); return ok; }
#else
static int g_rt_path(GSlice p,char *buf) { if(p.len<0 || p.len>=4096) return 0; if(p.len) { const char *src=(const char*)g_rt_addr(p.base); if(memchr(src,0,(size_t)p.len)) return 0; memcpy(buf,src,(size_t)p.len); } buf[p.len]=0; return 1; }
GS_API int g_os_read_file(GSlice path,GRef out) {
    char s[4096]; if(!g_rt_path(path,s)) return 0;
    int fd=open(s,O_RDONLY); if(fd<0) return 0;
    GArray a; memcpy(&a,g_rt_addr(out),sizeof a);
    struct stat st; int ok=1;
    if(fstat(fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size>0 && a.region!=NULL) {
        int64_t sz=(int64_t)st.st_size;
        if(sz>INT64_MAX-a.len) { close(fd); g_panic("array length overflow"); }
        g_rt_reserve((GRef)&a,3,-1,0,1,a.len+sz,NULL);
        unsigned char *dst=a.data+(size_t)a.len;
        int64_t got=0;
        while(got<sz) {
            ssize_t n=read(fd,dst+(size_t)got,(size_t)(sz-got));
            if(n>0) got+=n;
            else if(n==0) break;
            else if(errno!=EINTR) { ok=0; break; }
        }
        if(ok && got>0) {
            int64_t next=a.len+got;
            a.len=next;
            if(next>a.region->capacity)a.region->capacity=next;
            a.region->width=1;
            a.region->stack.top=dst+(size_t)got;
#if !defined(GS_NO_HIGH_WATER)
            uint64_t nused=(uint64_t)(a.region->stack.top-a.region->base);
            if(nused>a.region->high_water)a.region->high_water=nused;
#endif
        }
        if(ok && got==sz) {
            unsigned char b[16384];
            for(;;) {
                ssize_t n=read(fd,b,sizeof b);
                if(n>0) g_rt_bytes(&a,b,(int64_t)n);
                else if(n==0) break;
                else if(errno!=EINTR) { ok=0; break; }
            }
        }
    } else {
        unsigned char b[16384];
        for(;;) {
            ssize_t n=read(fd,b,sizeof b);
            if(n>0) g_rt_bytes(&a,b,(int64_t)n);
            else if(n==0) break;
            else if(errno!=EINTR) { ok=0; break; }
        }
    }
    close(fd);
    memcpy(g_rt_addr(out),&a,sizeof a);
    return ok;
}
GS_API int g_os_write_mode(GSlice path,GSlice data,const char *mode) { char s[4096]; if(!g_rt_path(path,s)) return 0; FILE *f=fopen(s,mode); if(!f) return 0; int ok=fwrite(g_rt_addr(data.base),1,(size_t)data.len,f)==(size_t)data.len; return fclose(f)==0 && ok; }
GS_API int g_os_write_atomic(GSlice path,GSlice data) { char s[4096],tmp[4112]; if(!g_rt_path(path,s)) return 0; size_t n=(size_t)path.len; memcpy(tmp,s,n); memcpy(tmp+n,".tmp-XXXXXX",12); int fd=mkstemp(tmp); if(fd<0) return 0; FILE *f=fdopen(fd,"wb"); if(!f) { close(fd); unlink(tmp); return 0; } int ok=fwrite(g_rt_addr(data.base),1,(size_t)data.len,f)==(size_t)data.len; if(fflush(f)||fsync(fd)) ok=0; if(fclose(f)) ok=0; if(ok && rename(tmp,s)) ok=0; if(!ok) unlink(tmp); return ok; }
GS_API int g_os_kind(GSlice path) { char s[4096]; struct stat st; if(!g_rt_path(path,s) || stat(s,&st)) return 0; if(S_ISDIR(st.st_mode)) return 2; return 1; }
GS_API int g_os_line(GRef out) { GArray a; memcpy(&a,g_rt_addr(out),sizeof a); int64_t start=a.len; int c; int any=0; while((c=fgetc(stdin))!=EOF) { any=1; if(c==10) break; unsigned char b=(unsigned char)c; g_rt_bytes(&a,&b,1); } if(c==10 && a.len>start && a.data[a.len-1]==13) a.len--; memcpy(g_rt_addr(out),&a,sizeof a); return any; }
GS_API void g_os_stdin(GRef out) { GArray a; memcpy(&a,g_rt_addr(out),sizeof a); unsigned char b[16384]; size_t n; while((n=fread(b,1,sizeof b,stdin))) g_rt_bytes(&a,b,(int64_t)n); memcpy(g_rt_addr(out),&a,sizeof a); }
GS_API void g_os_arg(int64_t i,GRef out) { if(i<0 || i>=g_argc) return; GArray a; memcpy(&a,g_rt_addr(out),sizeof a); g_rt_bytes(&a,g_argv[i],(int64_t)strlen(g_argv[i])); memcpy(g_rt_addr(out),&a,sizeof a); }
GS_API int g_os_env(GSlice name,GRef out) { char n[4096]; const char *v=g_rt_path(name,n)?getenv(n):NULL; if(!v) return 0; GArray a; memcpy(&a,g_rt_addr(out),sizeof a); g_rt_bytes(&a,v,(int64_t)strlen(v)); memcpy(g_rt_addr(out),&a,sizeof a); return 1; }
GS_API int64_t g_os_time(int monotonic) { struct timespec t; clockid_t c=CLOCK_REALTIME; if(monotonic) c=CLOCK_MONOTONIC; if(clock_gettime(c,&t)) return 0; return (int64_t)t.tv_sec*1000000000+t.tv_nsec; }
GS_API void g_os_sleep(int64_t ms) {
    if (ms <= 0) return;
    struct timespec end, now, ts;
    ts.tv_sec = (time_t)(ms / 1000);
    ts.tv_nsec = (long)((ms % 1000) * 1000000);
    clock_gettime(CLOCK_MONOTONIC, &end);
    end.tv_sec += ts.tv_sec;
    end.tv_nsec += ts.tv_nsec;
    if (end.tv_nsec >= 1000000000) { end.tv_sec++; end.tv_nsec -= 1000000000; }
    while (nanosleep(&ts, NULL) != 0 && errno == EINTR) {
        clock_gettime(CLOCK_MONOTONIC, &now);
        ts.tv_sec = end.tv_sec - now.tv_sec;
        ts.tv_nsec = end.tv_nsec - now.tv_nsec;
        if (ts.tv_nsec < 0) { ts.tv_sec--; ts.tv_nsec += 1000000000; }
        if (ts.tv_sec < 0) break;
    }
}
GS_API uint64_t g_os_random(void) { uint64_t n=0; FILE *f=fopen("/dev/urandom","rb"); if(f) { if(fread(&n,1,sizeof n,f)!=sizeof n) n=0; fclose(f); } if(!n) n=(uint64_t)g_os_time(0)^(uint64_t)(uintptr_t)&n; n^=n>>30; n*=UINT64_C(0xbf58476d1ce4e5b9); n^=n>>27; n*=UINT64_C(0x94d049bb133111eb); return n^(n>>31); }
GS_API int g_os_list(GSlice path,GRef out) { char s[4096]; if(!g_rt_path(path,s)) return 0; DIR *d=opendir(s); if(!d) return 0; char **names=NULL; size_t n=0,cap=0; struct dirent *e; while((e=readdir(d))) { if(!strcmp(e->d_name,".") || !strcmp(e->d_name,"..") || strchr(e->d_name,10)) continue; if(n==cap) { cap=cap*2+16; names=realloc(names,cap*sizeof *names); if(!names) gs_panic("out of memory"); } names[n]=strdup(e->d_name); n++; } closedir(d); qsort(names,n,sizeof *names,g_rt_sort_names); GArray a; memcpy(&a,g_rt_addr(out),sizeof a); for(size_t i=0;i<n;i++) { g_rt_bytes(&a,names[i],(int64_t)strlen(names[i])); g_rt_bytes(&a,"\n",1); free(names[i]); } free(names); memcpy(g_rt_addr(out),&a,sizeof a); return 1; }
GS_API int g_os_path_op(GSlice path,int op) { char s[4096]; if(!g_rt_path(path,s)) return 0; if(op==0) return unlink(s)==0; if(op==1) return rmdir(s)==0; if(mkdir(s,0777)==0) return 1; return errno==EEXIST && g_os_kind(path)==2; }
GS_API int g_os_rename(GSlice from,GSlice to) { char a[4096],b[4096]; if(!g_rt_path(from,a) || !g_rt_path(to,b)) return 0; return rename(a,b)==0; }
GS_API int64_t g_os_realpath(GSlice path,GSlice out) {
    char buffer[4096];
    if (!g_rt_path(path,buffer) || out.len<=0) return -1;
    char *canonical=realpath(buffer,NULL);
    if (!canonical) return -1;
    size_t n=strlen(canonical);
    int64_t result=-1;
    if (n<(size_t)out.len) { memcpy(g_rt_addr(out.base),canonical,n); result=(int64_t)n; }
    free(canonical);
    return result;
}
GS_API int g_os_resource(GRef out) {
    char path[4096]; ssize_t n=0;
#ifdef __APPLE__
    uint32_t cap=(uint32_t)sizeof path;
    if(_NSGetExecutablePath(path,&cap)!=0) return 0;
    char *resolved=realpath(path,NULL);
    if(!resolved) return 0;
    size_t rl=strlen(resolved);
    if(rl>=sizeof path) { free(resolved); return 0; }
    memcpy(path,resolved,rl+1); free(resolved); n=(ssize_t)rl;
#else
    n=readlink("/proc/self/exe",path,sizeof path);
    if(n<=0 || n==(ssize_t)sizeof path) return 0;
#endif
    while(n>0 && path[n-1]!='/') n--; if(!n) return 0; GArray a; memcpy(&a,g_rt_addr(out),sizeof a); g_rt_bytes(&a,path,n); memcpy(g_rt_addr(out),&a,sizeof a); return 1;
}
#endif

GS_API int g_os_read_stdin_max(GRef out,int64_t max) {
    GArray a; memcpy(&a,g_rt_addr(out),sizeof a); unsigned char b[16384]; int64_t got=0;
    while(got<max){size_t want=sizeof b;if(max-got<(int64_t)sizeof b)want=(size_t)(max-got);size_t n=fread(b,1,want,stdin);if(!n)break;g_rt_bytes(&a,b,(int64_t)n);got+=(int64_t)n;}
    memcpy(g_rt_addr(out),&a,sizeof a); return got>0;
}

GS_API int g_os_random_bytes(GSlice out) {
    if (!out.len) return 1;
    if (out.len < 0 || (uint64_t)out.len > SIZE_MAX) return 0;
    unsigned char *p = (unsigned char *)g_rt_addr(out.base);
    size_t n = (size_t)out.len;
#ifdef _WIN32
    HMODULE lib = LoadLibraryExW(L"bcryptprimitives.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!lib) return 0;
    typedef BOOL (WINAPI *ProcessRandom)(PBYTE, SIZE_T);
    ProcessRandom fill = (ProcessRandom)GetProcAddress(lib, "ProcessPrng");
    int ok = fill && fill(p, n);
    FreeLibrary(lib);
    return ok;
#elif defined(__ANDROID__) && __ANDROID_API__ < 28
    return 0;
#else
    /* getentropy accepts at most 256 bytes. The seed fallback is never
       appropriate for random_bytes, even after a partial fill. */
    while (n) {
        size_t part = n;
        if (part > 256) part = 256;
        if (getentropy(p, part) != 0) return 0;
        p += part;
        n -= part;
    }
    return 1;
#endif
}

GS_API int64_t g_os_read_file_range(GSlice path, int64_t offset, int64_t limit, GRef out) {
    if (offset < 0 || limit < 0) return -1;
#ifdef _WIN32
    wchar_t name[4096];
    if (g_rt_wpath(path, name) < 0) return -1;
    FILE *file = _wfopen(name, L"rb");
    int seek_ok = file && !_fseeki64(file, offset, SEEK_SET);
#else
    char name[4096];
    if (!g_rt_path(path, name)) return -1;
    FILE *file = fopen(name, "rb");
    int seek_ok = file && (int64_t)(off_t)offset == offset && !fseeko(file, (off_t)offset, SEEK_SET);
#endif
    if (!file) return -1;
    if (!seek_ok) { fclose(file); return -1; }
    GArray a;
    memcpy(&a, g_rt_addr(out), sizeof a);
    unsigned char buf[16384];
    unsigned char *top = a.region ? a.region->stack.top : NULL;
    unsigned char *entry = a.region ? a.region->entry : NULL;
    int64_t capacity = a.region ? a.region->capacity : 0;
    int64_t width = a.region ? a.region->width : 0, got = 0;
    while (got < limit) {
        size_t want = limit - got < (int64_t)sizeof buf ? (size_t)(limit - got) : sizeof buf;
        size_t n = fread(buf, 1, want, file);
        if (!n) break;
        g_rt_bytes(&a, buf, (int64_t)n);
        got += (int64_t)n;
    }
    if (ferror(file)) {
        if (a.region) {
            a.region->stack.top = top ? top : a.region->base;
            a.region->capacity = capacity;
            a.region->width = width;
            a.region->entry = entry;
        }
        got = -1;
    } else {
        memcpy(g_rt_addr(out), &a, sizeof a);
    }
    fclose(file);
    return got;
}
#endif
