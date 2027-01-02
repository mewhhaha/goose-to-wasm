/* What a native program of gosling needs besides Goose's runtime: memory, the
   instructions that C has no operator for, and what a host does for Wasm. */
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int8_t i8; typedef int16_t i16; typedef int32_t i32; typedef int64_t i64; typedef float f32; typedef double f64;
#ifdef _WIN32
#define G_EXPORT __declspec(dllexport)
#else
#define G_EXPORT __attribute__((visibility("default")))
#endif
#define G_ANY(T) typedef T a_##T __attribute__((aligned(1), may_alias));
G_ANY(u8) G_ANY(u16) G_ANY(u32) G_ANY(u64) G_ANY(i8) G_ANY(i16) G_ANY(i32) G_ANY(f32) G_ANY(f64)
#define G_AT(T, a) (*(a_##T *)(a))
#define G_P(a) ((u8 *)(a))
#define L40(a) G_AT(u32, a)
#define L41(a) G_AT(u64, a)
#define L42(a) G_AT(f32, a)
#define L43(a) G_AT(f64, a)
#define L44(a) ((u32)(i32)G_AT(i8, a))
#define L45(a) ((u32)G_AT(u8, a))
#define L46(a) ((u32)(i32)G_AT(i16, a))
#define L47(a) ((u32)G_AT(u16, a))
#define L48(a) ((u64)(int64_t)G_AT(i8, a))
#define L49(a) ((u64)G_AT(u8, a))
#define L50(a) ((u64)(int64_t)G_AT(i16, a))
#define L51(a) ((u64)G_AT(u16, a))
#define L52(a) ((u64)(int64_t)G_AT(i32, a))
#define L53(a) ((u64)G_AT(u32, a))
#define S54(a, v) G_AT(u32, a) = (v)
#define S55(a, v) G_AT(u64, a) = (v)
#define S56(a, v) G_AT(f32, a) = (v)
#define S57(a, v) G_AT(f64, a) = (v)
#define S58(a, v) G_AT(u8, a) = (u8)(v)
#define S59(a, v) G_AT(u16, a) = (u16)(v)
#define S60(a, v) G_AT(u8, a) = (u8)(v)
#define S61(a, v) G_AT(u16, a) = (u16)(v)
#define S62(a, v) G_AT(u32, a) = (u32)(v)
#define g_copy(to, from, size) memmove((void *)(to), (const void *)(from), (size_t)(size))
#define g_fill(to, byte, size) memset((void *)(to), (int)(byte), (size_t)(size))
#define G_TEXT(x) #x
#define G_LINE(x) G_TEXT(x)
#define G_SYMBOL(name) G_LINE(__USER_LABEL_PREFIX__) name
static inline u32 g_clz32(u32 v) { return v ? (u32)__builtin_clz(v) : 32; }
static inline u32 g_ctz32(u32 v) { return v ? (u32)__builtin_ctz(v) : 32; }
static inline u64 g_clz64(u64 v) { return v ? (u64)__builtin_clzll(v) : 64; }
static inline u64 g_ctz64(u64 v) { return v ? (u64)__builtin_ctzll(v) : 64; }
static inline u32 g_rotl32(u32 v, u32 n) { return v << (n & 31) | v >> (-n & 31); }
static inline u64 g_rotl64(u64 v, u64 n) { return v << (n & 63) | v >> (-n & 63); }
static inline u32 g_div32(u32 a, u32 b) { if (b == ~0u && a == 1u << 31) gs_panic("integer overflow in division"); return b == ~0u ? 0u - a : (u32)((i32)a / (i32)b); }
static inline u32 g_rem32(u32 a, u32 b) { return b == ~0u ? 0u : (u32)((i32)a % (i32)b); }
static inline u64 g_div64(u64 a, u64 b) { if (b == ~0ull && a == 1ull << 63) gs_panic("integer overflow in division"); return b == ~0ull ? 0ull - a : (u64)((i64)a / (i64)b); }
static inline u64 g_rem64(u64 a, u64 b) { return b == ~0ull ? 0ull : (u64)((i64)a % (i64)b); }
static inline u32 g_bits32(f32 v) { u32 b; memcpy(&b, &v, 4); return b; }
static inline u64 g_bits64(f64 v) { u64 b; memcpy(&b, &v, 8); return b; }
static inline f32 g_float32(u32 b) { f32 v; memcpy(&v, &b, 4); return v; }
static inline f64 g_float64(u64 b) { f64 v; memcpy(&v, &b, 8); return v; }
static inline f64 g_min(f64 a, f64 b) { return a != a || b != b ? a + b : a == b ? (signbit(a) ? a : b) : a < b ? a : b; }
static inline f64 g_max(f64 a, f64 b) { return a != a || b != b ? a + b : a == b ? (signbit(a) ? b : a) : a > b ? a : b; }
static inline f32 g_minf(f32 a, f32 b) { return a != a || b != b ? a + b : a == b ? (signbit(a) ? a : b) : a < b ? a : b; }
static inline f32 g_maxf(f32 a, f32 b) { return a != a || b != b ? a + b : a == b ? (signbit(a) ? b : a) : a > b ? a : b; }
/* Numbers that don't fit become the nearest one that does, and none becomes 0. */
#define G_NEAREST(name, T, R, I, low, high, least, most) static inline R name(T v) { return v != v ? (R)0 : v < (T)(low) ? (R)(least) : v >= (T)(high) ? (R)(most) : (R)(I)v; }
G_NEAREST(g_trunc0, f32, u32, i32, -2147483648.0, 2147483648.0, INT32_MIN, INT32_MAX)
G_NEAREST(g_trunc1, f32, u32, u32, 0, 4294967296.0, 0, UINT32_MAX)
G_NEAREST(g_trunc2, f64, u32, i32, -2147483648.0, 2147483648.0, INT32_MIN, INT32_MAX)
G_NEAREST(g_trunc3, f64, u32, u32, 0, 4294967296.0, 0, UINT32_MAX)
G_NEAREST(g_trunc4, f32, u64, i64, -9223372036854775808.0, 9223372036854775808.0, INT64_MIN, INT64_MAX)
G_NEAREST(g_trunc5, f32, u64, u64, 0, 18446744073709551616.0, 0, UINT64_MAX)
G_NEAREST(g_trunc6, f64, u64, i64, -9223372036854775808.0, 9223372036854775808.0, INT64_MIN, INT64_MAX)
G_NEAREST(g_trunc7, f64, u64, u64, 0, 18446744073709551616.0, 0, UINT64_MAX)

/* For programs that ask for it by this name, which Goose's runtime doesn't have. */
static inline i64 gs_os_realpath(sl_u8 path, sl_u8 out) {
#ifdef _WIN32
    (void)path; (void)out; return -1;
#else
    i64 size = -1; char *name = out.len > 0 && path.len >= 0 && !memchr(path.data, 0, (size_t)path.len) ? (char *)malloc((size_t)path.len + 1) : NULL; if (!name) return -1;
    memcpy(name, path.data, (size_t)path.len); name[path.len] = 0; char *real = realpath(name, NULL); free(name); if (!real) return -1;
    if ((i64)strlen(real) < out.len) { size = (i64)strlen(real); memcpy(out.data, real, (size_t)size); } free(real); return size;
#endif
}

/* Memory. Every thread has globals of its own, and room for its arrays, one
   stride for each. Only what is touched takes memory. What the program's units
   share is made by the first of them. */
G_SHARED const u8 g_texts[G_TEXTS];
G_SHARED GS_TLS u64 g_room, g_top, g_end;
#if G_NEAR /* Distances of 32 bits lead from anything to anything: all of it is in one region. */
G_SHARED GS_TLS u8 *g_memory; G_SHARED GS_TLS u64 g_frame;
#define G_LOW (((u64)G_BYTES + 63 & ~63ull) + G_STRIDE)
#define G_FRAME(v, size) v = g_frame; g_frame += size; if (g_frame > g_room) g_deep()
#define G_LEAVE(v) g_frame = v
#else
#define G_FRAME(v, size) _Alignas(16) u8 frame[size]; v = (u64)frame
#define G_LEAVE(v)
G_SHARED GS_TLS _Alignas(16) u8 g_memory[G_BYTES];
#define G_LOW 0
#endif
#define G_M ((u64)g_memory)
#define G_T ((u64)g_texts)
#define G_NO_RETURN __attribute__((noreturn, noinline, cold))
G_NO_RETURN G_FN void g_stop(u64 what);
G_NO_RETURN G_FN void g_outside(u64 what, u64 index, u64 length);
G_NO_RETURN G_FN void g_deep(void);
G_FN void h_write(u64 at, u32 size);
G_FN void h_print_i64(u64 v);
G_FN void h_print_u64(u64 v);
G_FN void h_print_f64(f64 v);
G_FN void h_print_f32(f32 v);
G_FN void h_print_bool(u32 v);
G_FN void h_newline(void);
G_FN void g_ends_with(u32 code);
G_FN void g_discard(u64 at, u32 byte, u64 size); G_FN void g_trim(u64 a, u32 b, u64 c);
G_NO_RETURN G_FN void h_abort(u64 at, u32 size, u32 place);
G_NO_RETURN G_FN void h_exit(u32 code);
G_FN u32 h_format_f64(u64 at, f64 v);
G_FN u32 h_format_f32(u64 at, f32 v);
#if G_THREADS
G_FN u64 h_hardware_threads(void);
G_FN u64 h_thread_spawn(u32 id, u64 at, u32 size, u32 contained);
G_FN u32 h_thread_wait(u64 id, u32 with_message, u64 to);
G_FN u32 h_qput(u32 queue, u64 at, u32 size);
G_FN u32 h_qget(u32 queue, u32 timed, u64 milliseconds, u64 to);
G_FN u32 h_qpoll(u32 queue, u64 to);
G_FN u32 h_qlimit(u32 queue, u64 most);
#endif

/* The line that called the standard library. */
G_SHARED GS_TLS u32 g_site;
#if G_HOST
G_SHARED GS_TLS int g_busy; G_SHARED int g_begun;
#define G_ENTER if (g_busy) gs_panic("exported function called while Goose code is running on this thread (§7.11)"); if (!g_begun) gs_panic("goose_init must be called before exported functions"); g_busy = 1;
#define G_LEFT g_busy = 0;
#else
/* A program with its own `main` always runs when C calls one of its functions. */
#define G_ENTER gs_panic("exported function called while Goose code is running on this thread (§7.11)");
#define G_LEFT
#endif
/* What is there once. Another name than that of the slices, as tools cut the text there. */
#define G_FIRST_UNIT G_IN_UNIT(0)
#if G_FIRST_UNIT
static const u8 g_image[G_IMAGE];
static const char *const g_files[G_FILES];
static const char *const g_reasons[39];
static void g_places(void); G_FN void g_start(void); G_FN void g_work(u32 id, u64 at, u32 size);
static GS_TLS gs_stack g_region;
#ifdef GS_SEPARATE_RUNTIME
size_t g_runtime_region_usable(void);
#define gs_region_usable g_runtime_region_usable()
#endif
static void g_open(void) {
    u64 from = (u64)gs_reserve_region(&g_region) + 63 & ~63ull; g_room = from + G_LOW; g_region.top = (u8 *)g_room; g_end = from + gs_region_usable - 4096; g_top = g_room + G_GLOBAL_STACKS * G_STRIDE;
#if G_NEAR
    g_memory = (u8 *)from; g_frame = g_room - G_STRIDE;
#endif
    memcpy(g_memory, g_image, G_IMAGE); g_places();
}
static GS_TLS int g_worker;
static u64 g_place(u64 what) { u64 place = what >> 8 & 0xffffffffff; return place ? place : g_site; }
G_NO_RETURN void g_stop(u64 what) {
    if ((what & 255) == 27) {
        static const char *const units[] = {"bytes", "KB", "MB", "GB", "TB"}; u64 room = G_STRIDE; int unit = 0; char text[256];
        while (unit < 4 && room % 1024 == 0) { room /= 1024; unit++; }
        int size = snprintf(text, sizeof text, "data stack overflow: a value on %s data stacks grew past the %llu %s reserved for it; --stack-reserve or -DGS_STACK_RESERVE raises the reservation", g_worker ? "a worker's" : "main's", (unsigned long long)room, units[unit]);
        gs_abort_msg((const u8 *)text, size, g_files[g_place(what) >> 20], (int)(g_place(what) & 0xfffff));
    }
    const char *why = g_reasons[what & 255]; u64 place = g_place(what); gs_abort_msg((const u8 *)why, (i64)strlen(why), g_files[place >> 20], (int)(place & 0xfffff));
}
static const char *const g_numbers[] = {"", "", "", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64"};
/* `what` has the line and the reason, and above bit 48 what the numbers are (USED_ in ir.goose) and their type. */
G_NO_RETURN void g_outside(u64 what, u64 a, u64 b) {
    static const char *const ways[] = {"", "+", "-", "*", "/"}; u64 place = g_place(what), way = what >> 48 & 15; int line = (int)(place & 0xfffff); f64 number;
    const char *file = g_files[place >> 20], *type = g_numbers[what >> 52], *why = (what & 255) == 15 ? "changes the value" : "out of range";
    if (way == 0) gs_idxfail((i64)a, (i64)b, file, line);
    if (way < 5) gs_ovf((i64)a, ways[way], (i64)b, type, file, line);
    if (way == 5) gs_ovf_neg((i64)a, type, file, line);
    if (way == 6) gs_asfail_i(why, (i64)a, type, file, line);
    if (way == 7) gs_asfail_u(why, a, type, file, line);
    memcpy(&number, &a, 8); gs_asfail_f(why, number, way == 9, type, file, line);
}
G_NO_RETURN void g_deep(void) { gs_stack_overflow((void *)g_top); }

/* What is printed goes out line by line. */
static GS_TLS u8 *g_line; static GS_TLS size_t g_line_size, g_line_room;
static u8 *g_more(size_t size) {
    if (g_line_size + size > g_line_room) { g_line_room = (g_line_size + size) * 2; g_line = (u8 *)realloc(g_line, g_line_room); if (!g_line) gs_panic("out of memory"); }
    return g_line + g_line_size;
}
void h_write(u64 at, u32 size) { memcpy(g_more(size), (const void *)at, size); g_line_size += size; }
void h_print_i64(u64 v) { g_line_size += (size_t)gs_fmt_i64(g_more(32), (i64)v); }
void h_print_u64(u64 v) { g_line_size += (size_t)gs_fmt_u64(g_more(32), v); }
void h_print_f64(f64 v) { g_line_size += (size_t)gs_fmt_f64(g_more(64), v); }
void h_print_f32(f32 v) { g_line_size += (size_t)gs_fmt_f32(g_more(64), v); }
void h_print_bool(u32 v) { g_line_size += (size_t)gs_fmt_bool(g_more(8), v); }
void h_newline(void) { *g_more(1) = '\n'; gs_out_bytes(g_line, (i64)g_line_size + 1); g_line_size = 0; }
G_NO_RETURN void h_abort(u64 at, u32 size, u32 place) { gs_abort_msg((const u8 *)at, size, g_files[place >> 20], (int)(place & 0xfffff)); }
/* Makes zeros of whole pages, which the system gets back where it can. */
#ifndef _WIN32
#include <sys/mman.h>
#include <unistd.h>
#endif
void g_discard(u64 at, u32 byte, u64 size) {
    (void)byte; u64 end = at + size;
#ifndef _WIN32
    u64 page = (u64)sysconf(_SC_PAGESIZE), from = (at + page - 1) / page * page, to = end / page * page;
#ifdef __APPLE__
    int done = from < to && mmap((void *)from, to - from, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0) != MAP_FAILED;
#else
    int done = from < to && madvise((void *)from, to - from, MADV_DONTNEED) == 0;
#endif
    if (done) { memset((void *)at, 0, from - at); at = to; }
#endif
    memset((void *)at, 0, end - at);
}
static inline void g_rest(u64 array, u64 step) { u64 at = G_AT(u64, array), end = at + G_AT(u64, array + 8) * step; if (at) g_discard(end, 0, at + G_STRIDE - end); }
static int g_result; G_FN void g_ends_with(u32 code) { g_result = (int)code; }
G_NO_RETURN void h_exit(u32 code) { gs_exit((i32)code); }
u32 h_format_f64(u64 at, f64 v) { return (u32)gs_fmt_f64((u8 *)at, v); }
u32 h_format_f32(u64 at, f32 v) { return (u32)gs_fmt_f32((u8 *)at, v); }

#if G_THREADS
static gs_queue g_queues[G_THREADS]; static GS_TLS void *g_received;
u64 h_hardware_threads(void) { return (u64)gs_hardware_threads(); }
static void g_entry(u8 *packet) {
    u32 head[2]; memcpy(head, packet, 8);
#if G_HOST
    g_busy = 1;
#endif
    g_open(); g_work(head[0], (u64)packet + 8, head[1]); }
static void g_run(void (*entry)(u8 *), u8 *packet) { entry(packet); }
static void g_leave(void) { free(g_received); g_received = NULL; free(g_line); g_line = NULL; g_line_size = g_line_room = 0; }
u64 h_thread_spawn(u32 id, u64 at, u32 size, u32 contained) {
    u8 *packet = (u8 *)malloc((size_t)size + 8); if (!packet) gs_panic("out of memory spawning thread");
    memcpy(packet, &id, 4); memcpy(packet + 4, &size, 4); memcpy(packet + 8, (const void *)at, size);
    i64 thread = gs_thread_start(g_run, g_leave, g_entry, packet, (i64)size + 8, (int)contained); free(packet); return (u64)thread;
}
/* What is received stays until the next comes. */
static void g_receive(void *held, const void *data, i64 size, u64 to) { free(g_received); g_received = held; S55(to, (u64)data); S54(to + 8, (u32)size); }
u32 h_thread_wait(u64 id, u32 with_message, u64 to) {
    u8 *message = NULL; i64 size = 0; u8 fine = gs_thread_wait((i64)id, with_message ? &message : NULL, &size, "", 0);
    if (with_message) g_receive(message, message, size, to); return fine;
}
static u32 g_take(gs_qnode *node, u64 to) { if (!node) return 0; g_receive(node, node + 1, node->size, to); return 1; }
u32 h_qput(u32 queue, u64 at, u32 size) { return gs_qput(&g_queues[queue], (const void *)at, size); }
u32 h_qget(u32 queue, u32 timed, u64 milliseconds, u64 to) { return g_take(timed ? gs_qwait(&g_queues[queue], (i64)milliseconds) : gs_qget(&g_queues[queue]), to); }
u32 h_qpoll(u32 queue, u64 to) { return g_take(gs_qpoll(&g_queues[queue]), to); }
u32 h_qlimit(u32 queue, u64 most) { if ((i64)most <= 0) return 0; gs_qlimit(&g_queues[queue], (i64)most, "", 0); return 1; }
#endif
#if G_LIBRARIES
static void g_libraries(void);
#endif
static void g_begin(int argc, char **argv) {
    gs_rt_start(argc, argv, G_STACKS * G_STRIDE + G_LOW, GS_STACK_GAP, GS_STACK_BUDGET, 1, 1);
#if G_THREADS
    for (int i = 0; i < G_THREADS; i++) gs_qinit(&g_queues[i]);
#endif
#if G_LIBRARIES
    g_libraries();
#endif
    g_open(); g_start();
}
#if G_HOST
/* Part of another program, which starts and ends this one and calls what it exports. */
G_EXPORT void goose_init(int argc, char **argv) { if (g_begun) return; g_begun = 1; g_busy = 1; g_begin(argc, argv); g_busy = 0; }
G_EXPORT void goose_exit(void) {
    if (!g_begun) return; gs_rt_stop();
#if G_THREADS
    for (int i = 0; i < G_THREADS; i++) gs_qfree(&g_queues[i]);
    free(g_received); g_received = NULL;
#endif
    g_begun = g_busy = 0;
}
#else
int main(int argc, char **argv) {
    gs_raise_main_stack(); g_begin(argc, argv);
#if GS_STACK_STATS
    gs_stack_stats(G_STACKS);
#endif
    return g_result;
}
#endif
#endif
