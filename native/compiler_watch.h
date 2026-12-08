/* Deduplicated parent-directory inotify watcher with persistent fd and stat()
   verification. Atomic renames (tmp -> target) deliver IN_MOVED_TO on the parent
   directory without invalidating watches or degrading to 100 ms polling. */
#if defined(__linux__)
#include <unistd.h>
#include <time.h>
#include <poll.h>
#include <sys/stat.h>
#include <sys/inotify.h>
#include <sys/vfs.h>
#include <linux/magic.h>

typedef struct {
    char *path;
    int wd;
    int local;
} GWatchDir;

typedef struct {
    int dir_idx;
    int extra_wd;
    const char *full_path;
    const char *base_name;
    int local;
    int dirty;
    int has_stat;
    uint64_t dev;
    uint64_t ino;
    int64_t size;
    int64_t mtime_sec;
    int64_t mtime_nsec;
} GWatchProbe;

static GWatchDir *g_watch_dirs;
static size_t g_watch_dir_count;
static GWatchProbe *g_watch_probes;
static size_t g_watch_count, g_watch_cursor;
static char *g_watch_paths_buf;
static size_t g_watch_paths_len;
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

static void g_watch_record_stat(GWatchProbe *probe) {
    struct stat st;
    if (stat(probe->full_path, &st) == 0) {
        probe->has_stat = 1;
        probe->dev = (uint64_t)st.st_dev;
        probe->ino = (uint64_t)st.st_ino;
        probe->size = (int64_t)st.st_size;
        probe->mtime_sec = (int64_t)st.st_mtim.tv_sec;
        probe->mtime_nsec = (int64_t)st.st_mtim.tv_nsec;
    } else {
        probe->has_stat = 0;
        probe->dev = 0; probe->ino = 0; probe->size = 0;
        probe->mtime_sec = 0; probe->mtime_nsec = 0;
    }
}

static int g_watch_stat_changed(const GWatchProbe *probe, int64_t now_sec) {
    struct stat st;
    if (stat(probe->full_path, &st) != 0) return probe->has_stat != 0;
    if (!probe->has_stat) return 1;
    if ((uint64_t)st.st_dev != probe->dev || (uint64_t)st.st_ino != probe->ino ||
        (int64_t)st.st_size != probe->size ||
        (int64_t)st.st_mtim.tv_sec != probe->mtime_sec ||
        (int64_t)st.st_mtim.tv_nsec != probe->mtime_nsec) return 1;
    /* Guard against coarse same-second filesystem timestamps on fallback scans. */
    if (!probe->local && (int64_t)st.st_mtim.tv_sec == now_sec) return 1;
    return 0;
}

static void g_watch_free_all(void) {
    if (g_watch_fd >= 0) { close(g_watch_fd); g_watch_fd = -1; }
    for (size_t i = 0; i < g_watch_dir_count; ++i) free(g_watch_dirs[i].path);
    free(g_watch_dirs); g_watch_dirs = NULL; g_watch_dir_count = 0;
    free(g_watch_probes); g_watch_probes = NULL; g_watch_count = 0; g_watch_cursor = 0;
    free(g_watch_paths_buf); g_watch_paths_buf = NULL; g_watch_paths_len = 0;
    g_watch_poll = 0;
}

static int g_watch_add_dir(const char *dir_path) {
    for (size_t i = 0; i < g_watch_dir_count; ++i) {
        if (strcmp(g_watch_dirs[i].path, dir_path) == 0) return (int)i;
    }
    GWatchDir *next = realloc(g_watch_dirs, (g_watch_dir_count + 1) * sizeof *g_watch_dirs);
    if (!next) return -1;
    g_watch_dirs = next;
    size_t len = strlen(dir_path);
    char *copy = malloc(len + 1);
    if (!copy) return -1;
    memcpy(copy, dir_path, len + 1);
    unsigned mask = IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_DELETE |
                    IN_MOVED_FROM | IN_MODIFY | IN_ATTRIB | IN_DELETE_SELF | IN_MOVE_SELF;
    int wd = inotify_add_watch(g_watch_fd, copy, IN_MASK_ADD | mask);
    int local = wd >= 0 && g_watch_local(copy);
    int idx = (int)g_watch_dir_count++;
    g_watch_dirs[idx].path = copy;
    g_watch_dirs[idx].wd = wd;
    g_watch_dirs[idx].local = local;
    return idx;
}

static int g_watch_drain_inotify(void) {
    int overflow = 0;
    union { struct inotify_event alignment; char bytes[16384]; } buf;
    for (;;) {
        ssize_t n = read(g_watch_fd, buf.bytes, sizeof buf.bytes);
        if (n <= 0) break;
        for (ssize_t i = 0; i < n;) {
            struct inotify_event *e = (struct inotify_event *)(buf.bytes + i);
            if (e->mask & IN_Q_OVERFLOW) {
                overflow = 1;
            } else {
                int dir_lost = (e->mask & (IN_IGNORED | IN_DELETE_SELF | IN_MOVE_SELF)) != 0;
                for (size_t d = 0; d < g_watch_dir_count; ++d) {
                    if (g_watch_dirs[d].wd == e->wd && dir_lost) {
                        g_watch_dirs[d].local = 0;
                        g_watch_poll = 1;
                    }
                }
                for (size_t j = 0; j < g_watch_count; ++j) {
                    GWatchProbe *p = &g_watch_probes[j];
                    if (p->extra_wd >= 0 && p->extra_wd == e->wd) {
                        p->dirty = 1;
                        if (dir_lost) { p->local = 0; g_watch_poll = 1; }
                        continue;
                    }
                    if (p->dir_idx < 0 || g_watch_dirs[p->dir_idx].wd != e->wd) continue;
                    if (dir_lost || e->len == 0 || p->base_name[0] == 0 || strcmp(e->name, p->base_name) == 0) {
                        p->dirty = 1;
                        if (dir_lost) { p->local = 0; g_watch_poll = 1; }
                    }
                }
            }
            i += (ssize_t)(sizeof *e + e->len);
        }
    }
    return overflow;
}

static int g_watch_setup(GSlice paths) {
    const char *start = (const char *)g_address(paths.base);
    size_t plen = (size_t)paths.len;
    if (g_watch_fd >= 0 && g_watch_paths_buf && plen == g_watch_paths_len &&
        memcmp(g_watch_paths_buf, start, plen) == 0) {
        /* Probe set unchanged: keep persistent inotify fd and directory watches alive! */
        int overflow = g_watch_drain_inotify();
        if (overflow) {
            struct timespec now; clock_gettime(CLOCK_REALTIME, &now);
            for (size_t j = 0; j < g_watch_count; ++j) {
                if (g_watch_stat_changed(&g_watch_probes[j], (int64_t)now.tv_sec)) {
                    g_watch_probes[j].dirty = 1;
                }
            }
        }
        g_watch_cursor = 0;
        return 1;
    }
    g_watch_free_all();
    g_watch_fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (g_watch_fd < 0) return 0;
    g_watch_paths_buf = malloc(plen + 1);
    if (!g_watch_paths_buf) { g_watch_free_all(); return 0; }
    memcpy(g_watch_paths_buf, start, plen);
    g_watch_paths_buf[plen] = 0;
    g_watch_paths_len = plen;

    const char *buf_start = g_watch_paths_buf, *buf_end = buf_start + plen;
    size_t count = 0;
    for (const char *p = buf_start; p < buf_end; ++p) count += (*p == 0);
    g_watch_probes = calloc(count ? count : 1, sizeof *g_watch_probes);
    if (!g_watch_probes) { g_watch_free_all(); return 0; }

    for (const char *p = buf_start; p < buf_end;) {
        const char *zero = memchr(p, 0, (size_t)(buf_end - p));
        if (!zero) { g_watch_free_all(); return 0; }
        GWatchProbe *probe = &g_watch_probes[g_watch_count++];
        probe->full_path = p;
        probe->extra_wd = -1;
        probe->dir_idx = -1;

        const char *slash = strrchr(p, '/');
        char parent[4096];
        size_t dir_len = slash ? (size_t)(slash - p) : 0;
        if (!slash) {
            parent[0] = '.'; parent[1] = 0;
            probe->base_name = p;
        } else if (dir_len == 0) {
            parent[0] = '/'; parent[1] = 0;
            probe->base_name = slash + 1;
        } else if (dir_len < sizeof parent) {
            memcpy(parent, p, dir_len); parent[dir_len] = 0;
            probe->base_name = slash + 1;
        } else {
            parent[0] = 0;
            probe->base_name = slash + 1;
        }

        if (parent[0] != 0) {
            int didx = g_watch_add_dir(parent);
            probe->dir_idx = didx;
            if (didx >= 0 && g_watch_dirs[didx].wd >= 0) {
                probe->local = g_watch_dirs[didx].local;
            }
        }
        /* If the probe itself is a symlink, also watch its target inode directly. */
        struct stat lst;
        if (lstat(p, &lst) == 0 && S_ISLNK(lst.st_mode)) {
            unsigned mask = IN_CLOSE_WRITE | IN_ATTRIB | IN_MODIFY | IN_MOVE_SELF | IN_DELETE_SELF;
            probe->extra_wd = inotify_add_watch(g_watch_fd, p, IN_MASK_ADD | mask);
            if (probe->extra_wd < 0 || !g_watch_local(p)) probe->local = 0;
        }
        if (!probe->local) g_watch_poll = 1;
        g_watch_record_stat(probe);
        probe->dirty = 1;
        p = zero + 1;
    }
    g_watch_deadline = g_watch_ms() + 1000;
    return 1;
}

static void g_watch_wait_events(void) {
    int64_t remaining = g_watch_deadline - g_watch_ms();
    int timeout = remaining < 0 ? 0 : remaining > 1000 ? 1000 : (int)remaining;
    if (g_watch_poll && timeout > 100) timeout = 100;
    struct pollfd item = { g_watch_fd, POLLIN, 0 };
    int polled = poll(&item, 1, timeout);
    int full = polled < 0 || g_watch_ms() >= g_watch_deadline;
    if (polled > 0) {
        if (g_watch_drain_inotify()) full = 1;
        /* Coalesce back-to-back events already ready in the kernel buffer. */
        while (poll(&item, 1, 0) > 0) {
            if (g_watch_drain_inotify()) full = 1;
        }
    }
    if (full || g_watch_poll) {
        if (full) g_watch_deadline = g_watch_ms() + 1000;
        struct timespec now; clock_gettime(CLOCK_REALTIME, &now);
        for (size_t j = 0; j < g_watch_count; ++j) {
            if (g_watch_probes[j].dirty) continue;
            if (full || !g_watch_probes[j].local) {
                if (g_watch_stat_changed(&g_watch_probes[j], (int64_t)now.tv_sec)) {
                    g_watch_probes[j].dirty = 1;
                }
            }
        }
    }
    g_watch_cursor = 0;
}
#endif

static int g_watch_events(GSlice paths, int setup) {
#if defined(__linux__)
    if (setup) return g_watch_setup(paths);
    if (g_watch_fd >= 0) {
        if (!paths.len) { g_watch_wait_events(); return 1; }
        if (g_watch_cursor >= g_watch_count) return 1;
        GWatchProbe *probe = &g_watch_probes[g_watch_cursor++];
        int dirty = probe->dirty;
        probe->dirty = 0;
        if (dirty) g_watch_record_stat(probe);
        return dirty;
    }
#endif
    (void)paths; (void)setup; return 0;
}
