/* Native watch sessions use events to wake the existing content verifier.
   The timeout also covers missing paths, remote mounts and exhausted watches. */
#if defined(__linux__)
#include <poll.h>
#include <sys/inotify.h>
#endif

static int g_watch_events(GSlice paths, int setup) {
#if defined(__linux__)
    static int fd = -1;
    if (setup) {
        if (fd >= 0) close(fd);
        fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        if (fd < 0) return 0;
        const char *path = (const char *)g_address(paths.base);
        const char *end = path + paths.len;
        unsigned changes = IN_CLOSE_WRITE | IN_ATTRIB | IN_MOVE_SELF | IN_DELETE_SELF;
        while (path < end) {
            const char *zero = memchr(path, 0, (size_t)(end - path));
            if (!zero) break;
            if (inotify_add_watch(fd, path, IN_MASK_ADD | changes) < 0) {
                /* A missing import may appear through a rename in its parent. */
                const char *slash = strrchr(path, '/');
                char parent[4096] = ".";
                size_t len = slash ? (size_t)(slash - path) : 0;
                if (slash && !len) strcpy(parent, "/");
                else if (len && len < sizeof(parent)) {
                    memcpy(parent, path, len);
                    parent[len] = 0;
                }
                if (len < sizeof(parent))
                    inotify_add_watch(fd, parent, IN_MASK_ADD | changes | IN_CREATE | IN_MOVED_TO);
            }
            path = zero + 1;
        }
        return 1;
    }
    if (fd >= 0) {
        struct pollfd item = {fd, POLLIN, 0};
        if (poll(&item, 1, 100) > 0 && (item.revents & POLLIN)) {
            char events[16384];
            /* One bounded drain also wakes the verifier on queue overflow. */
            ssize_t got = read(fd, events, sizeof(events));
            (void)got;
        }
        return 1;
    }
#endif
    (void)paths;
    (void)setup;
    return 0;
}
