/* Start before parsing or checking, then build each prefix independently. */
static void split_launch(int phase) {
    const char *value = getenv("GOOSE_NATIVE_SPLIT_PREFIX");
    if (!value) return;
    int selected = !strcmp(value, "parse") ? 1 : !strcmp(value, "check") ? 2 : 0;
    SPARSE_REQUIRE(selected);
    if (phase != selected) return;
    SPARSE_REQUIRE(!split_prefix && getenv("GOOSE_LEASE_LOOKAHEAD") &&
                   getenv("GOOSE_NATIVE_OWNERSHIP") && getenv("GOOSE_NATIVE_PUBLICATION") &&
                   !getenv("GOOSE_NATIVE_SOFT_DIRTY") && !getenv("GOOSE_NATIVE_POPULATE") &&
                   !getenv("GOOSE_LEASE_EXCHANGE"));
    owner_allocate();
    native_allocate();
    g_cpool_shutdown();
    split_prefix = true;
    look_state.pid = fork();
    SPARSE_REQUIRE(look_state.pid >= 0);
    if (!look_state.pid) {
        split_worker = true;
        close(owned_fd[0]);
        close(native_signals[0]);
        int null_fd = open("/dev/null", O_WRONLY | O_CLOEXEC);
        SPARSE_REQUIRE(null_fd >= 0);
        SPARSE_REQUIRE(dup2(null_fd, STDOUT_FILENO) == STDOUT_FILENO);
        SPARSE_REQUIRE(dup2(null_fd, STDERR_FILENO) == STDERR_FILENO);
        close(null_fd);
    } else {
        close(owned_fd[1]);
        close(native_signals[1]);
    }
}

static void split_end(void) {
    if (split_worker) _exit(85);
    if (!split_prefix || !look_state.pid) return;
    if (kill(look_state.pid, SIGTERM) < 0 && errno != ESRCH) abort();
    int status;
    pid_t done;
    do { done = waitpid(look_state.pid, &status, 0); } while (done < 0 && errno == EINTR);
    SPARSE_REQUIRE(done == look_state.pid);
    look_state.pid = 0;
}

static void split_report(void) {
    int64_t advance = (int64_t)native_shared->split_worker_at - (int64_t)native_shared->launch;
    fprintf(stderr, "NATIVE_SPLIT %" PRId64 "\n", advance);
}
