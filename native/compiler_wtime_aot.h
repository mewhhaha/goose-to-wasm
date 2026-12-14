/* Lazy in-process wtime-aot WtimeAotSession loader for native compiler builds.
   Eliminates temp .goose.wasm I/O, shell/fork overhead, and disk cache reloads
   across --watch / --daemon iterations, while preserving transparent fallback
   to the wtime-aot CLI when libgoose_wtime_aot is absent or WTIME_AOT_BIN is set. */
#if !defined(_WIN32)
#include <dlfcn.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#define G_WTIME_AOT_LIBNAME "libgoose_wtime_aot.dylib"
#else
#define G_WTIME_AOT_LIBNAME "libgoose_wtime_aot.so"
#endif

typedef void *(*GWtimeSessionNewFn)(void);
typedef void (*GWtimeSessionFreeFn)(void *);
typedef int32_t (*GWtimeEmitElfFn)(
    void *session, int32_t arch, int32_t opt_level, int32_t jobs,
    const uint8_t *inc_cache_ptr, size_t inc_cache_len,
    const uint8_t *wasm_ptr, size_t wasm_len,
    const uint8_t *out_ptr, size_t out_len,
    char *err_buf, size_t err_cap);

static int g_wtime_aot_state; /* 0=unloaded, 1=ready, -1=unavailable */
static void *g_wtime_aot_handle;
static void *g_wtime_aot_session;
static GWtimeSessionFreeFn g_wtime_aot_free_fn;
static GWtimeEmitElfFn g_wtime_aot_emit_fn;

static void g_wtime_aot_shutdown(void) {
    if (g_wtime_aot_session && g_wtime_aot_free_fn) {
        g_wtime_aot_free_fn(g_wtime_aot_session);
        g_wtime_aot_session = NULL;
    }
}

static void *g_wtime_aot_try_open(const char *path) {
    if (!path || !*path) return NULL;
    if (access(path, R_OK) != 0) return NULL;
    return dlopen(path, RTLD_NOW | RTLD_LOCAL);
}

static void g_wtime_aot_load(void) {
    if (g_wtime_aot_state != 0) return;
    g_wtime_aot_state = -1;
    const char *env_lib = getenv("GOOSEW_WTIME_AOT_LIB");
    void *h = NULL;
    if (env_lib && *env_lib) {
        h = g_wtime_aot_try_open(env_lib);
    }
    if (!h) {
        char exe[4096];
        ssize_t n = 0;
#ifdef __APPLE__
        uint32_t cap = (uint32_t)sizeof exe;
        if (_NSGetExecutablePath(exe, &cap) == 0) {
            char *res = realpath(exe, NULL);
            if (res) {
                size_t rl = strlen(res);
                if (rl < sizeof exe) { memcpy(exe, res, rl + 1); n = (ssize_t)rl; }
                free(res);
            }
        }
#else
        n = readlink("/proc/self/exe", exe, sizeof exe - 1);
        if (n > 0) exe[n] = 0;
#endif
        while (n > 0 && exe[n - 1] != '/') n--;
        if (n > 0) {
            exe[n] = 0;
            const char *rels[] = {
                G_WTIME_AOT_LIBNAME,
                "../../host/wtime-aot-ffi/target/release/" G_WTIME_AOT_LIBNAME,
                "../../../host/wtime-aot-ffi/target/release/" G_WTIME_AOT_LIBNAME,
                "../../../../host/wtime-aot-ffi/target/release/" G_WTIME_AOT_LIBNAME,
            };
            char cand[4608];
            for (size_t i = 0; !h && i < sizeof rels / sizeof rels[0]; i++) {
                int len = snprintf(cand, sizeof cand, "%s%s", exe, rels[i]);
                if (len > 0 && (size_t)len < sizeof cand) h = g_wtime_aot_try_open(cand);
            }
        }
    }
    if (!h) h = g_wtime_aot_try_open("build/bin/" G_WTIME_AOT_LIBNAME);
    if (!h) h = g_wtime_aot_try_open("host/wtime-aot-ffi/target/release/" G_WTIME_AOT_LIBNAME);
    if (!h) return;
    GWtimeSessionNewFn new_fn = (GWtimeSessionNewFn)dlsym(h, "goose_wtime_session_new");
    GWtimeSessionFreeFn free_fn = (GWtimeSessionFreeFn)dlsym(h, "goose_wtime_session_free");
    GWtimeEmitElfFn emit_fn = (GWtimeEmitElfFn)dlsym(h, "goose_wtime_emit_elf");
    if (!new_fn || !free_fn || !emit_fn) { dlclose(h); return; }
    void *sess = new_fn();
    if (!sess) { dlclose(h); return; }
    g_wtime_aot_handle = h;
    g_wtime_aot_session = sess;
    g_wtime_aot_free_fn = free_fn;
    g_wtime_aot_emit_fn = emit_fn;
    atexit(g_wtime_aot_shutdown);
    g_wtime_aot_state = 1;
}

static int64_t g_wtime_aot_emit(int64_t arch, int64_t opt_level, int64_t jobs,
                                GSlice cache_dir, GSlice wasm, GSlice out_path) {
    const char *override_bin = getenv("WTIME_AOT_BIN");
    if (override_bin && *override_bin) return -1;
    g_wtime_aot_load();
    if (g_wtime_aot_state != 1) return -1;
    // Speculative AOT overlap hooks: arch=-1 probes support, arch=-2 (x64) or
    // arch=-4 (aarch64) prepares an ELF image on the overlap worker using the
    // cached WtimeAotSession, arch=-3 writes or frees it on main.
    static void *g_wtime_prepared_image;
    typedef void *(*GWtimePrepareFullFn)(void *, int32_t, int32_t, int32_t, const uint8_t *, size_t, const uint8_t *, size_t);
    typedef void *(*GWtimePrepareOptFn)(void *, int32_t, int32_t, const uint8_t *, size_t);
    typedef int32_t (*GWtimeFinishFn)(void *, const uint8_t *, size_t);
    static GWtimePrepareFullFn g_wtime_prepare_full_fn;
    static GWtimePrepareOptFn g_wtime_prepare_fn;
    static GWtimeFinishFn g_wtime_finish_fn;
    if (arch == -1) {
        g_wtime_prepare_full_fn = (GWtimePrepareFullFn)dlsym(g_wtime_aot_handle, "goose_wtime_prepare_opt");
        g_wtime_prepare_fn = (GWtimePrepareOptFn)dlsym(g_wtime_aot_handle, "goose_wtime_prepare_x64_opt");
        g_wtime_finish_fn = (GWtimeFinishFn)dlsym(g_wtime_aot_handle, "goose_wtime_finish_x64");
        if (g_wtime_prepare_full_fn && g_wtime_finish_fn && !g_wtime_prepared_image) return 2;
        return (g_wtime_prepare_fn && g_wtime_finish_fn && !g_wtime_prepared_image) ? 1 : 0;
    }
    if (arch == -2 || arch == -4) {
        if (g_wtime_prepared_image || wasm.len <= 0) return 1;
        int32_t target_arch = (arch == -4) ? 1 : 0;
        const uint8_t *cptr = cache_dir.len > 0 ? (const uint8_t *)g_address(cache_dir.base) : NULL;
        size_t clen = (size_t)(cache_dir.len > 0 ? cache_dir.len : 0);
        if (g_wtime_prepare_full_fn) {
            g_wtime_prepared_image = g_wtime_prepare_full_fn(
                g_wtime_aot_session, target_arch, (int32_t)opt_level, (int32_t)jobs,
                cptr, clen, (const uint8_t *)g_address(wasm.base), (size_t)wasm.len);
        } else if (target_arch == 0 && g_wtime_prepare_fn) {
            g_wtime_prepared_image = g_wtime_prepare_fn(
                g_wtime_aot_session, (int32_t)opt_level, (int32_t)jobs,
                (const uint8_t *)g_address(wasm.base), (size_t)wasm.len);
        }
        return g_wtime_prepared_image ? 0 : 1;
    }
    if (arch == -3) {
        if (!g_wtime_finish_fn || !g_wtime_prepared_image) return 1;
        void *owned = g_wtime_prepared_image;
        g_wtime_prepared_image = NULL;
        return (int64_t)g_wtime_finish_fn(
            owned, out_path.len > 0 ? (const uint8_t *)g_address(out_path.base) : NULL,
            (size_t)(out_path.len > 0 ? out_path.len : 0));
    }
    const uint8_t *cptr = cache_dir.len > 0 ? (const uint8_t *)g_address(cache_dir.base) : NULL;
    const uint8_t *wptr = wasm.len > 0 ? (const uint8_t *)g_address(wasm.base) : NULL;
    const uint8_t *optr = out_path.len > 0 ? (const uint8_t *)g_address(out_path.base) : NULL;
    char err[1024];
    err[0] = 0;
    int32_t rc = g_wtime_aot_emit_fn(
        g_wtime_aot_session, (int32_t)arch, (int32_t)opt_level, (int32_t)jobs,
        cptr, (size_t)(cache_dir.len > 0 ? cache_dir.len : 0),
        wptr, (size_t)(wasm.len > 0 ? wasm.len : 0),
        optr, (size_t)(out_path.len > 0 ? out_path.len : 0),
        err, sizeof err);
    if (rc != 0) {
        fprintf(stderr, "wtime-aot: %s\n", err[0] ? err : "AOT compilation failed");
        return (int64_t)rc;
    }
    return 0;
}
#else
static int64_t g_wtime_aot_emit(int64_t arch, int64_t opt_level, int64_t jobs,
                                GSlice cache_dir, GSlice wasm, GSlice out_path) {
    (void)arch; (void)opt_level; (void)jobs; (void)cache_dir; (void)wasm; (void)out_path;
    return -1;
}
#endif
