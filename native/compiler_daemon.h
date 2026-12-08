/* Local Unix-socket resident compiler daemon for sub-15ms one-shot CLI builds.
   Reuses WatchSession + CgWatchImage + g_watch_fd across client invocations with
   umask(0077), SO_PEERCRED uid isolation, and flock-serialized auto-spawn. */
#if defined(__linux__)
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include <signal.h>
#include <limits.h>

static const char *const g_daemon_env_keys[] = {
    "GOOSE_STDLIB",
    "NO_COLOR",
    "CLICOLOR_FORCE",
    "GOOSE_WASM_HOST",
    "CC",
    "WTIME_AOT_BIN",
    "PATH",
    "TMPDIR",
    "GOOSE_UPSTREAM",
    "GOOSEW_DAEMON_IDLE_SECS"
};
#define G_DAEMON_ENV_COUNT ((int)(sizeof(g_daemon_env_keys) / sizeof(g_daemon_env_keys[0])))
#define G_DAEMON_MAGIC 0x31445747u /* "GWD1" LE */
#define G_DAEMON_PROTO 1u
#define G_DAEMON_MAX_FRAME (64u * 1024u * 1024u)

#ifndef G_SHARED
#define G_SHARED static
#endif
#ifndef G_INIT
#define G_INIT(v) = v
#endif
G_SHARED volatile sig_atomic_t g_daemon_stop_flag;
G_SHARED int g_daemon_listen_fd G_INIT(-1);
G_SHARED int g_daemon_client_fd G_INIT(-1);
G_SHARED int g_daemon_saved_out G_INIT(-1);
G_SHARED int g_daemon_saved_err G_INIT(-1);
G_SHARED int g_daemon_cap_out G_INIT(-1);
G_SHARED int g_daemon_cap_err G_INIT(-1);
G_SHARED int64_t g_daemon_builds;
G_SHARED int64_t g_daemon_idle_override;
G_SHARED char g_daemon_sock_path[256];

static void g_daemon_sig_handler(int sig) {
    (void)sig;
    g_daemon_stop_flag = 1;
}

static uint64_t g_daemon_fnv1a(uint64_t seed, const void *data, size_t len) {
    const uint8_t *p = (const uint8_t *)data;
    uint64_t h = seed;
    for (size_t i = 0; i < len; ++i) {
        h ^= (uint64_t)p[i];
        h *= UINT64_C(1099511628211);
    }
    return h;
}

static int g_daemon_resolve_sock(GSlice sock_override, char *out, size_t out_cap) {
    if (sock_override.len > 0) {
        size_t n = (size_t)sock_override.len;
        if (n + 1 > out_cap || n >= sizeof(((struct sockaddr_un *)0)->sun_path)) return 0;
        memcpy(out, g_address(sock_override.base), n);
        out[n] = 0;
        return 1;
    }
    const char *env_sock = getenv("GOOSEW_DAEMON_SOCK");
    if (env_sock && env_sock[0]) {
        size_t n = strlen(env_sock);
        if (n + 1 > out_cap || n >= sizeof(((struct sockaddr_un *)0)->sun_path)) return 0;
        memcpy(out, env_sock, n + 1);
        return 1;
    }
    const char *base_dir = getenv("XDG_RUNTIME_DIR");
    if (!base_dir || !base_dir[0] || access(base_dir, W_OK | X_OK) != 0) base_dir = "/tmp";
    size_t blen = strlen(base_dir);
    while (blen > 1 && base_dir[blen - 1] == '/') blen--;

    struct stat exe_st;
    memset(&exe_st, 0, sizeof(exe_st));
    stat("/proc/self/exe", &exe_st);
    int64_t id_words[5] = {
        (int64_t)exe_st.st_dev, (int64_t)exe_st.st_ino, (int64_t)exe_st.st_size,
        (int64_t)exe_st.st_mtim.tv_sec, (int64_t)exe_st.st_mtim.tv_nsec
    };
    char cwd_buf[4096];
    char *real_cwd = realpath(".", cwd_buf);
    if (!real_cwd) {
        if (!getcwd(cwd_buf, sizeof(cwd_buf))) { cwd_buf[0] = '.'; cwd_buf[1] = 0; }
        real_cwd = cwd_buf;
    }
    size_t clen = strlen(real_cwd);
    uint64_t h1 = g_daemon_fnv1a(UINT64_C(14695981039346656037), id_words, sizeof(id_words));
    h1 = g_daemon_fnv1a(h1, real_cwd, clen);
    uint64_t h2 = g_daemon_fnv1a(UINT64_C(0x9e3779b97f4a7c15), real_cwd, clen);
    h2 = g_daemon_fnv1a(h2, id_words, sizeof(id_words));

    int n = snprintf(out, out_cap, "%.*s/goosew-d-%u-%08x%08x.sock",
                     (int)blen, base_dir, (unsigned)geteuid(),
                     (unsigned)(h1 ^ (h1 >> 32)), (unsigned)(h2 ^ (h2 >> 32)));
    if (n <= 0 || (size_t)n >= out_cap || (size_t)n >= sizeof(((struct sockaddr_un *)0)->sun_path)) {
        n = snprintf(out, out_cap, "/tmp/goosew-d-%u-%08x%08x.sock",
                     (unsigned)geteuid(), (unsigned)(h1 ^ (h1 >> 32)), (unsigned)(h2 ^ (h2 >> 32)));
        if (n <= 0 || (size_t)n >= out_cap || (size_t)n >= sizeof(((struct sockaddr_un *)0)->sun_path)) return 0;
    }
    return 1;
}

static int g_daemon_write_all(int fd, const void *buf, size_t len) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t done = 0;
    while (done < len) {
        ssize_t n = send(fd, p + done, len - done, MSG_NOSIGNAL);
        if (n < 0) {
            if (errno == EINTR) continue;
            return 0;
        }
        if (n == 0) return 0;
        done += (size_t)n;
    }
    return 1;
}

static int g_daemon_read_all(int fd, void *buf, size_t len) {
    uint8_t *p = (uint8_t *)buf;
    size_t done = 0;
    while (done < len) {
        ssize_t n = recv(fd, p + done, len - done, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            return 0;
        }
        if (n == 0) return 0;
        done += (size_t)n;
    }
    return 1;
}

static int g_daemon_connect_once(const char *sock_path) {
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return -1;
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    size_t slen = strlen(sock_path);
    if (slen >= sizeof(addr.sun_path)) { close(fd); return -1; }
    memcpy(addr.sun_path, sock_path, slen + 1);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static int g_daemon_spawn_server(const char *sock_path) {
    char exe_path[4096];
    ssize_t elen = readlink("/proc/self/exe", exe_path, sizeof(exe_path) - 1);
    if (elen <= 0) return 0;
    exe_path[elen] = 0;
    pid_t pid = fork();
    if (pid < 0) return 0;
    if (pid == 0) {
        setsid();
        pid_t grand = fork();
        if (grand != 0) _exit(0);
        int devnull = open("/dev/null", O_RDWR);
        if (devnull >= 0) {
            dup2(devnull, STDIN_FILENO);
            dup2(devnull, STDOUT_FILENO);
            dup2(devnull, STDERR_FILENO);
            if (devnull > 2) close(devnull);
        }
        char *const argv[4] = { exe_path, (char *)"--daemon-serve", (char *)sock_path, NULL };
        execv(exe_path, argv);
        _exit(127);
    }
    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    return 1;
}

static int g_daemon_connect_or_spawn(const char *sock_path, int allow_spawn) {
    int fd = g_daemon_connect_once(sock_path);
    if (fd >= 0 || !allow_spawn) return fd;

    char lock_path[300];
    int ln = snprintf(lock_path, sizeof(lock_path), "%s.lock", sock_path);
    if (ln <= 0 || (size_t)ln >= sizeof(lock_path)) return -1;
    mode_t old_um = umask(0077);
    int lfd = open(lock_path, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    umask(old_um);
    if (lfd >= 0) {
        while (flock(lfd, LOCK_EX) < 0 && errno == EINTR) {}
    }
    fd = g_daemon_connect_once(sock_path);
    if (fd < 0) {
        unlink(sock_path);
        if (g_daemon_spawn_server(sock_path)) {
            for (int attempt = 0; attempt < 1500; ++attempt) {
                fd = g_daemon_connect_once(sock_path);
                if (fd >= 0) break;
                struct timespec ts = { 0, 2000000 }; /* 2 ms */
                nanosleep(&ts, NULL);
            }
        }
    }
    if (lfd >= 0) {
        flock(lfd, LOCK_UN);
        close(lfd);
    }
    return fd;
}

static void g_daemon_pack_env(uint8_t **out_buf, uint32_t *out_len) {
    size_t cap = 512, len = 0;
    uint8_t *buf = (uint8_t *)malloc(cap);
    if (!buf) { *out_buf = NULL; *out_len = 0; return; }
    for (int i = 0; i < G_DAEMON_ENV_COUNT; ++i) {
        const char *val = getenv(g_daemon_env_keys[i]);
        uint32_t vlen = val ? (uint32_t)strlen(val) : 0;
        size_t need = len + 1 + (val ? 4 + (size_t)vlen : 0);
        if (need > cap) {
            while (cap < need) cap *= 2;
            uint8_t *nb = (uint8_t *)realloc(buf, cap);
            if (!nb) { free(buf); *out_buf = NULL; *out_len = 0; return; }
            buf = nb;
        }
        buf[len++] = val ? 1 : 0;
        if (val) {
            memcpy(buf + len, &vlen, 4); len += 4;
            if (vlen > 0) { memcpy(buf + len, val, vlen); len += vlen; }
        }
    }
    *out_buf = buf;
    *out_len = (uint32_t)len;
}

static void g_daemon_apply_env(const uint8_t *buf, uint32_t len) {
    size_t pos = 0;
    for (int i = 0; i < G_DAEMON_ENV_COUNT && pos < (size_t)len; ++i) {
        uint8_t present = buf[pos++];
        if (!present) {
            unsetenv(g_daemon_env_keys[i]);
        } else {
            if (pos + 4 > (size_t)len) break;
            uint32_t vlen = 0;
            memcpy(&vlen, buf + pos, 4); pos += 4;
            if (pos + (size_t)vlen > (size_t)len) break;
            char *tmp = (char *)malloc((size_t)vlen + 1);
            if (tmp) {
                if (vlen > 0) memcpy(tmp, buf + pos, vlen);
                tmp[vlen] = 0;
                setenv(g_daemon_env_keys[i], tmp, 1);
                if (strcmp(g_daemon_env_keys[i], "GOOSEW_DAEMON_IDLE_SECS") == 0) {
                    long iv = strtol(tmp, NULL, 10);
                    if (iv >= 1 && iv <= 86400) g_daemon_idle_override = (int64_t)iv;
                }
                free(tmp);
            }
            pos += (size_t)vlen;
        }
    }
}

static int g_daemon_send_response(int fd, int32_t code, const void *out_p, uint32_t out_n, const void *err_p, uint32_t err_n) {
    uint32_t hdr[3] = { (uint32_t)code, out_n, err_n };
    if (!g_daemon_write_all(fd, hdr, sizeof(hdr))) return 0;
    if (out_n > 0 && !g_daemon_write_all(fd, out_p, out_n)) return 0;
    if (err_n > 0 && !g_daemon_write_all(fd, err_p, err_n)) return 0;
    return 1;
}

static int g_daemon_make_cap_fd(void) {
    int fd = -1;
#if defined(__NR_memfd_create)
    fd = (int)syscall(__NR_memfd_create, "goosew-cap", 1U);
    if (fd >= 0) return fd;
#endif
    char tmpl[] = "/tmp/goosew-cap-XXXXXX";
    fd = mkstemp(tmpl);
    if (fd >= 0) {
        unlink(tmpl);
        fcntl(fd, F_SETFD, FD_CLOEXEC);
    }
    return fd;
}

static uint8_t *g_daemon_slurp_fd(int fd, uint32_t *out_len) {
    *out_len = 0;
    struct stat st;
    if (fd < 0 || fstat(fd, &st) != 0 || st.st_size <= 0) return NULL;
    if ((uint64_t)st.st_size > G_DAEMON_MAX_FRAME) return NULL;
    uint32_t sz = (uint32_t)st.st_size;
    uint8_t *buf = (uint8_t *)malloc(sz);
    if (!buf) return NULL;
    size_t done = 0;
    while (done < (size_t)sz) {
        ssize_t n = pread(fd, buf + done, (size_t)sz - done, (off_t)done);
        if (n < 0) {
            if (errno == EINTR) continue;
            free(buf); return NULL;
        }
        if (n == 0) break;
        done += (size_t)n;
    }
    *out_len = (uint32_t)done;
    return buf;
}

static void g_daemon_server_cleanup(void) {
    if (g_daemon_listen_fd >= 0) { close(g_daemon_listen_fd); g_daemon_listen_fd = -1; }
    if (g_daemon_sock_path[0]) {
        unlink(g_daemon_sock_path);
        char lock_path[300];
        if (snprintf(lock_path, sizeof(lock_path), "%s.lock", g_daemon_sock_path) < (int)sizeof(lock_path)) {
            unlink(lock_path);
        }
        g_daemon_sock_path[0] = 0;
    }
}

static int64_t g_daemon_client(int64_t mode, GSlice sock_override, GSlice argv_blob) {
    char sock_path[256];
    if (!g_daemon_resolve_sock(sock_override, sock_path, sizeof(sock_path))) return -1;
    if (mode == 1 || mode == 2) {
        int fd = g_daemon_connect_or_spawn(sock_path, 0);
        if (fd < 0) {
            if (mode == 1) {
                fprintf(stdout, "goosew: no daemon running (%s)\n", sock_path);
                fflush(stdout);
                return 1;
            }
            fprintf(stdout, "goosew: no daemon running\n");
            fflush(stdout);
            return 0;
        }
        uint32_t hdr[6] = { G_DAEMON_MAGIC, G_DAEMON_PROTO, (uint32_t)mode, 0, 0, 0 };
        int ok = g_daemon_write_all(fd, hdr, sizeof(hdr));
        uint32_t rhdr[3] = { 0, 0, 0 };
        if (ok) ok = g_daemon_read_all(fd, rhdr, sizeof(rhdr));
        if (ok && rhdr[1] <= G_DAEMON_MAX_FRAME && rhdr[2] <= G_DAEMON_MAX_FRAME) {
            if (rhdr[1] > 0) {
                uint8_t *ob = (uint8_t *)malloc(rhdr[1]);
                if (ob && g_daemon_read_all(fd, ob, rhdr[1])) { fwrite(ob, 1, rhdr[1], stdout); fflush(stdout); }
                free(ob);
            }
            if (rhdr[2] > 0) {
                uint8_t *eb = (uint8_t *)malloc(rhdr[2]);
                if (eb && g_daemon_read_all(fd, eb, rhdr[2])) { fwrite(eb, 1, rhdr[2], stderr); fflush(stderr); }
                free(eb);
            }
        }
        close(fd);
        return ok ? (int64_t)(int32_t)rhdr[0] : (mode == 1 ? 1 : 0);
    }

    char cwd_buf[4096];
    if (!getcwd(cwd_buf, sizeof(cwd_buf))) return -1;
    uint32_t cwd_len = (uint32_t)strlen(cwd_buf);
    uint8_t *env_buf = NULL;
    uint32_t env_len = 0;
    g_daemon_pack_env(&env_buf, &env_len);
    if (!env_buf) return -1;
    uint32_t argv_len = (uint32_t)argv_blob.len;

    for (int retry = 0; retry < 2; ++retry) {
        int fd = g_daemon_connect_or_spawn(sock_path, 1);
        if (fd < 0) break;
        uint32_t hdr[6] = { G_DAEMON_MAGIC, G_DAEMON_PROTO, 0u, cwd_len, env_len, argv_len };
        int ok = g_daemon_write_all(fd, hdr, sizeof(hdr)) &&
                 g_daemon_write_all(fd, cwd_buf, cwd_len) &&
                 (env_len == 0 || g_daemon_write_all(fd, env_buf, env_len)) &&
                 (argv_len == 0 || g_daemon_write_all(fd, g_address(argv_blob.base), argv_len));
        uint32_t rhdr[3] = { 0, 0, 0 };
        if (ok) ok = g_daemon_read_all(fd, rhdr, sizeof(rhdr));
        if (ok && rhdr[1] <= G_DAEMON_MAX_FRAME && rhdr[2] <= G_DAEMON_MAX_FRAME) {
            uint8_t *ob = rhdr[1] > 0 ? (uint8_t *)malloc(rhdr[1]) : NULL;
            uint8_t *eb = rhdr[2] > 0 ? (uint8_t *)malloc(rhdr[2]) : NULL;
            if ((rhdr[1] == 0 || (ob && g_daemon_read_all(fd, ob, rhdr[1]))) &&
                (rhdr[2] == 0 || (eb && g_daemon_read_all(fd, eb, rhdr[2])))) {
                if (rhdr[1] > 0) { fwrite(ob, 1, rhdr[1], stdout); fflush(stdout); }
                if (rhdr[2] > 0) { fwrite(eb, 1, rhdr[2], stderr); fflush(stderr); }
                free(ob); free(eb);
                close(fd);
                free(env_buf);
                return (int64_t)(int32_t)rhdr[0];
            }
            free(ob); free(eb);
        }
        close(fd);
    }
    free(env_buf);
    return -1;
}

static int64_t g_daemon_serve_next(GSlice sock_path, int64_t idle_secs, GRef out_argv, GRef out_cwd, GRef out_env) {
    if (g_daemon_listen_fd < 0) {
        if (!g_daemon_resolve_sock(sock_path, g_daemon_sock_path, sizeof(g_daemon_sock_path))) return 0;
        signal(SIGPIPE, SIG_IGN);
        signal(SIGTERM, g_daemon_sig_handler);
        signal(SIGINT, g_daemon_sig_handler);
        int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd < 0) return 0;
        struct sockaddr_un addr;
        memset(&addr, 0, sizeof(addr));
        addr.sun_family = AF_UNIX;
        size_t slen = strlen(g_daemon_sock_path);
        if (slen >= sizeof(addr.sun_path)) { close(fd); return 0; }
        memcpy(addr.sun_path, g_daemon_sock_path, slen + 1);
        mode_t old_um = umask(0077);
        unlink(g_daemon_sock_path);
        int bound = bind(fd, (struct sockaddr *)&addr, sizeof(addr)) == 0;
        if (bound) chmod(g_daemon_sock_path, 0600);
        umask(old_um);
        if (!bound || listen(fd, 32) != 0) {
            close(fd);
            unlink(g_daemon_sock_path);
            g_daemon_sock_path[0] = 0;
            return 0;
        }
        g_daemon_listen_fd = fd;
        const char *env_idle = getenv("GOOSEW_DAEMON_IDLE_SECS");
        if (env_idle && env_idle[0]) {
            long iv = strtol(env_idle, NULL, 10);
            if (iv >= 1 && iv <= 86400) g_daemon_idle_override = (int64_t)iv;
        }
    }

    int64_t eff_idle = g_daemon_idle_override > 0 ? g_daemon_idle_override : (idle_secs > 0 ? idle_secs : 600);
    int64_t deadline = g_watch_ms() + eff_idle * 1000;
    for (;;) {
        if (g_daemon_stop_flag) { g_daemon_server_cleanup(); return 0; }
        int64_t rem = deadline - g_watch_ms();
        if (rem <= 0) { g_daemon_server_cleanup(); return 0; }
        int timeout = rem > 5000 ? 5000 : (int)rem;

        struct pollfd pfds[2];
        pfds[0].fd = g_daemon_listen_fd;
        pfds[0].events = POLLIN;
        pfds[0].revents = 0;
        nfds_t nfds = 1;
        if (g_watch_fd >= 0) {
            pfds[1].fd = g_watch_fd;
            pfds[1].events = POLLIN;
            pfds[1].revents = 0;
            nfds = 2;
        }
        int pr = poll(pfds, nfds, timeout);
        if (pr < 0) {
            if (errno == EINTR) continue;
            g_daemon_server_cleanup();
            return 0;
        }
        if (nfds == 2 && (pfds[1].revents & POLLIN)) {
            g_watch_drain_inotify();
        }
        if (pr == 0 || !(pfds[0].revents & POLLIN)) continue;

        int cfd = accept(g_daemon_listen_fd, NULL, NULL);
        if (cfd < 0) continue;
        fcntl(cfd, F_SETFD, FD_CLOEXEC);

#if defined(SO_PEERCRED)
        struct { int32_t pid; uint32_t uid; uint32_t gid; } cred;
        socklen_t clen = (socklen_t)sizeof(cred);
        if (getsockopt(cfd, SOL_SOCKET, SO_PEERCRED, &cred, &clen) != 0 ||
            clen < (socklen_t)sizeof(cred) || cred.uid != (uint32_t)geteuid()) {
            close(cfd);
            continue;
        }
#endif
        uint32_t hdr[6];
        if (!g_daemon_read_all(cfd, hdr, sizeof(hdr)) ||
            hdr[0] != G_DAEMON_MAGIC || hdr[1] != G_DAEMON_PROTO ||
            hdr[3] > 65536u || hdr[4] > 1048576u || hdr[5] > 4194304u) {
            close(cfd);
            continue;
        }
        uint32_t cmd = hdr[2], cwd_len = hdr[3], env_len = hdr[4], argv_len = hdr[5];
        if (cmd == 1) {
            char msg[512];
            int mn = snprintf(msg, sizeof(msg), "goosew: daemon running (pid=%d, builds=%lld, sock=%s)\n",
                              (int)getpid(), (long long)g_daemon_builds, g_daemon_sock_path);
            if (mn < 0) mn = 0;
            g_daemon_send_response(cfd, 0, msg, (uint32_t)mn, "", 0);
            close(cfd);
            deadline = g_watch_ms() + eff_idle * 1000;
            continue;
        }
        if (cmd == 2) {
            const char *msg = "goosew: daemon stopped\n";
            g_daemon_send_response(cfd, 0, msg, (uint32_t)strlen(msg), "", 0);
            close(cfd);
            g_daemon_server_cleanup();
            return 0;
        }
        if (cmd != 0 || cwd_len == 0) {
            close(cfd);
            continue;
        }
        char *cwd_buf = (char *)malloc((size_t)cwd_len + 1);
        uint8_t *env_buf = env_len > 0 ? (uint8_t *)malloc(env_len) : NULL;
        uint8_t *argv_buf = argv_len > 0 ? (uint8_t *)malloc(argv_len) : NULL;
        int ok = cwd_buf != NULL &&
                 g_daemon_read_all(cfd, cwd_buf, cwd_len) &&
                 (env_len == 0 || (env_buf != NULL && g_daemon_read_all(cfd, env_buf, env_len))) &&
                 (argv_len == 0 || (argv_buf != NULL && g_daemon_read_all(cfd, argv_buf, argv_len)));
        if (!ok) {
            free(cwd_buf); free(env_buf); free(argv_buf);
            close(cfd);
            continue;
        }
        cwd_buf[cwd_len] = 0;
        if (chdir(cwd_buf) != 0) {
            const char *emsg = "goosew: daemon cannot chdir to client working directory\n";
            g_daemon_send_response(cfd, 1, "", 0, emsg, (uint32_t)strlen(emsg));
            free(cwd_buf); free(env_buf); free(argv_buf);
            close(cfd);
            continue;
        }
        g_daemon_idle_override = 0;
        if (env_len > 0) g_daemon_apply_env(env_buf, env_len);

        g_append_bytes(out_cwd, 3, -1, 0, cwd_buf, (int64_t)cwd_len);
        if (env_len > 0) g_append_bytes(out_env, 3, -1, 0, env_buf, (int64_t)env_len);
        if (argv_len > 0) g_append_bytes(out_argv, 3, -1, 0, argv_buf, (int64_t)argv_len);
        free(cwd_buf); free(env_buf); free(argv_buf);

        fflush(stdout);
        fflush(stderr);
        g_daemon_saved_out = dup(STDOUT_FILENO);
        g_daemon_saved_err = dup(STDERR_FILENO);
        if (g_daemon_saved_out >= 0) fcntl(g_daemon_saved_out, F_SETFD, FD_CLOEXEC);
        if (g_daemon_saved_err >= 0) fcntl(g_daemon_saved_err, F_SETFD, FD_CLOEXEC);
        g_daemon_cap_out = g_daemon_make_cap_fd();
        g_daemon_cap_err = g_daemon_make_cap_fd();
        if (g_daemon_cap_out >= 0) dup2(g_daemon_cap_out, STDOUT_FILENO);
        if (g_daemon_cap_err >= 0) dup2(g_daemon_cap_err, STDERR_FILENO);
        g_daemon_client_fd = cfd;
        return 1;
    }
}

static void g_daemon_serve_finish(int64_t exit_code) {
    fflush(stdout);
    fflush(stderr);
    if (g_daemon_saved_out >= 0) { dup2(g_daemon_saved_out, STDOUT_FILENO); close(g_daemon_saved_out); g_daemon_saved_out = -1; }
    if (g_daemon_saved_err >= 0) { dup2(g_daemon_saved_err, STDERR_FILENO); close(g_daemon_saved_err); g_daemon_saved_err = -1; }
    uint32_t out_n = 0, err_n = 0;
    uint8_t *out_p = g_daemon_slurp_fd(g_daemon_cap_out, &out_n);
    uint8_t *err_p = g_daemon_slurp_fd(g_daemon_cap_err, &err_n);
    if (g_daemon_cap_out >= 0) { close(g_daemon_cap_out); g_daemon_cap_out = -1; }
    if (g_daemon_cap_err >= 0) { close(g_daemon_cap_err); g_daemon_cap_err = -1; }
    if (g_daemon_client_fd >= 0) {
        g_daemon_send_response(g_daemon_client_fd, (int32_t)exit_code, out_p, out_n, err_p, err_n);
        close(g_daemon_client_fd);
        g_daemon_client_fd = -1;
    }
    free(out_p);
    free(err_p);
    g_daemon_builds++;
}
#else
static int64_t g_daemon_client(int64_t mode, GSlice sock_override, GSlice argv_blob) {
    (void)mode; (void)sock_override; (void)argv_blob; return -1;
}
static int64_t g_daemon_serve_next(GSlice sock_path, int64_t idle_secs, GRef out_argv, GRef out_cwd, GRef out_env) {
    (void)sock_path; (void)idle_secs; (void)out_argv; (void)out_cwd; (void)out_env; return 0;
}
static void g_daemon_serve_finish(int64_t exit_code) { (void)exit_code; }
#endif
