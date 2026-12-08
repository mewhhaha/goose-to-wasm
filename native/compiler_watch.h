/* Subscribe before checking probe contents. The verifier also scans local
   paths periodically and polls uncovered paths every 100 ms. */
#if defined(__linux__)
#include <unistd.h>
#include <time.h>
#include <poll.h>
#include <sys/inotify.h>
#include <sys/vfs.h>
#include <linux/magic.h>

typedef struct { int wd, local, dirty; } GWatchProbe;
static GWatchProbe *g_watch_probes;
static size_t g_watch_count, g_watch_cursor;
static int g_watch_fd = -1, g_watch_poll;
static int64_t g_watch_deadline;

static int64_t g_watch_ms(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}
static int g_watch_local(const char *path) {
    struct statfs fs;
    if (statfs(path, &fs)) return 0;
    return fs.f_type == EXT4_SUPER_MAGIC || fs.f_type == BTRFS_SUPER_MAGIC ||
           fs.f_type == TMPFS_MAGIC || fs.f_type == XFS_SUPER_MAGIC;
}
static int g_watch_setup(GSlice paths) {
    if (g_watch_fd >= 0) close(g_watch_fd);
    free(g_watch_probes);
    g_watch_probes = NULL; g_watch_count = 0; g_watch_cursor = 0; g_watch_poll = 0;
    g_watch_fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (g_watch_fd < 0) return 0;
    const char *start = (const char *)g_address(paths.base), *end = start + paths.len;
    size_t count = 0;
    for (const char *p = start; p < end; ++p) count += *p == 0;
    g_watch_probes = calloc(count, sizeof *g_watch_probes);
    if (!g_watch_probes) return 0;
    for (const char *p = start; p < end;) {
        const char *zero = memchr(p, 0, (size_t)(end-p));
        if (!zero) return 0;
        GWatchProbe *probe = &g_watch_probes[g_watch_count++];
        unsigned mask = IN_CLOSE_WRITE | IN_ATTRIB | IN_MOVE_SELF | IN_DELETE_SELF;
        probe->wd = inotify_add_watch(g_watch_fd, p, IN_MASK_ADD | mask);
        probe->local = probe->wd >= 0 && g_watch_local(p);
        if (probe->wd < 0) {
            const char *slash = strrchr(p, '/');
            char parent[4096] = ".";
            size_t len = slash ? (size_t)(slash-p) : 0;
            if (slash && !len) strcpy(parent, "/");
            else if (len && len < sizeof parent) { memcpy(parent,p,len); parent[len]=0; }
            if (len < sizeof parent) {
                probe->wd = inotify_add_watch(g_watch_fd,parent,IN_MASK_ADD | mask | IN_CREATE | IN_MOVED_TO);
                probe->local = probe->wd >= 0 && g_watch_local(parent);
            }
        }
        if (!probe->local) g_watch_poll = 1;
        probe->dirty = 1;
        p = zero+1;
    }
    g_watch_deadline = g_watch_ms()+1000;
    return 1;
}
static void g_watch_wait_events(void) {
    int64_t remaining = g_watch_deadline - g_watch_ms();
    int timeout = remaining < 0 ? 0 : remaining > 1000 ? 1000 : (int)remaining;
    if (g_watch_poll && timeout > 100) timeout = 100;
    struct pollfd item = {g_watch_fd,POLLIN,0};
    int polled = poll(&item,1,timeout);
    int full = polled < 0 || g_watch_ms() >= g_watch_deadline;
    if (polled > 0) {
        union { struct inotify_event alignment; char bytes[16384]; } buf;
        ssize_t n = read(g_watch_fd,buf.bytes,sizeof buf.bytes);
        if (n < 0) full = 1;
        for (ssize_t i = 0; i < n;) {
            struct inotify_event *e = (struct inotify_event *)(buf.bytes+i);
            if (e->mask & IN_Q_OVERFLOW) full = 1;
            for (size_t j = 0; j < g_watch_count; ++j) {
                GWatchProbe *p = &g_watch_probes[j];
                if (p->wd != e->wd) continue;
                p->dirty = 1;
                if (e->mask & (IN_IGNORED | IN_MOVE_SELF | IN_DELETE_SELF)) { p->local=0; g_watch_poll=1; }
            }
            i += sizeof *e + e->len;
        }
    }
    if (full) g_watch_deadline = g_watch_ms()+1000;
    for (size_t j=0;j<g_watch_count;++j) if (full || !g_watch_probes[j].local) g_watch_probes[j].dirty=1;
    g_watch_cursor=0;
}
#endif

static int g_watch_events(GSlice paths, int setup) {
#if defined(__linux__)
    if (setup) return g_watch_setup(paths);
    if (g_watch_fd >= 0) {
        if (!paths.len) { g_watch_wait_events(); return 1; }
        if (g_watch_cursor >= g_watch_count) return 1;
        GWatchProbe *probe = &g_watch_probes[g_watch_cursor++];
        int dirty = probe->dirty; probe->dirty = 0;
        return dirty;
    }
#endif
    (void)paths; (void)setup; return 0;
}
