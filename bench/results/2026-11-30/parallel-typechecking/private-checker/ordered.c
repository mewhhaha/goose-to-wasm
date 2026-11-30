/* Compare ordinary checking from exactly the same call checkpoint. */
static FILE *ordered_image;
static pid_t ordered_pid;
static int64_t ordered_target = -1, ordered_started;
static int64_t ordered_offset, ordered_sections, ordered_differences;
static int ordered_side, ordered_status;

int64_t gt_snapshot_ordered_begin(int64_t node) {
    if (ordered_image || ordered_side || ordered_target == -2) return 0;
    if (ordered_target < 0) {
        const char *value = getenv("GOOSE_COW_ORDERED_NODE");
        char *end = NULL;
        ordered_target = value == NULL ? -2 : (int64_t)strtoll(value, &end, 10);
        if (value && (end == value || *end != '\0' || ordered_target < 0)) ordered_target = -2;
    }
    if (node != ordered_target) return 0;
    g_cpool_shutdown();
    if (getenv("GOOSE_COW_ORDERED_TAKEOVER") != NULL) {
        fflush(NULL);
        pid_t delegated = fork();
        if (delegated < 0) {
            perror("checker takeover fork");
            ordered_target = -2;
            return 0;
        }
        if (delegated == 0) {
            ordered_target = -2;
            fprintf(stderr, "SNAPSHOT_TAKEOVER %" PRId64 "\n", node);
            return 0;
        }
        int status;
        pid_t got;
        do { got = waitpid(delegated, &status, 0); } while (got < 0 && errno == EINTR);
        if (got < 0) _exit(127);
        if (WIFEXITED(status)) _exit(WEXITSTATUS(status));
        if (WIFSIGNALED(status)) _exit(128 + WTERMSIG(status));
        _exit(127);
    }
    ordered_image = tmpfile();
    if (!ordered_image) { perror("checker snapshot temporary"); ordered_target = -2; return 0; }
    ordered_started = snapshot_clock(CLOCK_MONOTONIC);
    ordered_pid = fork();
    if (ordered_pid < 0) {
        perror("checker ordered fork");
        fclose(ordered_image);
        ordered_image = NULL;
        ordered_target = -2;
        return 0;
    }
    ordered_side = ordered_pid == 0 ? 1 : 2;
    return ordered_side;
}

void gt_snapshot_ordered_elapsed(int64_t side) {
    int64_t elapsed = snapshot_clock(CLOCK_MONOTONIC) - ordered_started;
    if (side == 2) {
        pid_t got;
        int status;
        do { got = waitpid(ordered_pid, &status, 0); } while (got < 0 && errno == EINTR);
        ordered_status = got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0;
        int64_t child_elapsed = 0;
        if (pread(fileno(ordered_image), &child_elapsed, sizeof child_elapsed, 0) != sizeof child_elapsed)
            ordered_status = 1;
        fprintf(stderr, "SNAPSHOT_ORDERED_TIMES %" PRId64 " %" PRId64 " %" PRId64 " %d\n",
                ordered_target, elapsed, child_elapsed, ordered_status);
    } else {
        if (pwrite(fileno(ordered_image), &elapsed, sizeof elapsed, 0) != sizeof elapsed) _exit(2);
    }
    ordered_offset = (int64_t)sizeof elapsed;
}

static int ordered_write(int fd, const void *data, size_t size, int64_t offset) {
    const unsigned char *bytes = data;
    while (size != 0) {
        ssize_t written = pwrite(fd, bytes, size, offset);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) return 0;
        bytes += written;
        offset += written;
        size -= (size_t)written;
    }
    return 1;
}

void gt_snapshot_ordered_section(int64_t section, const uint8_t *bytes, int64_t length) {
    if (ordered_status || length < 0) return;
    int fd = fileno(ordered_image);
    int64_t header[] = { section, length };
    if (ordered_side == 1) {
        if (!ordered_write(fd, header, sizeof header, ordered_offset) ||
            !ordered_write(fd, bytes, (size_t)length, ordered_offset + sizeof header)) _exit(2);
    } else {
        int64_t seen[2];
        if (pread(fd, seen, sizeof seen, ordered_offset) != sizeof seen || seen[0] != section || seen[1] < 0) {
            ordered_status = 1;
            return;
        }
        uint8_t chunk[32768];
        int64_t at = 0;
        int equal = seen[1] == length;
        while (equal && at < length) {
            int64_t size = length - at > (int64_t)sizeof chunk ? (int64_t)sizeof chunk : length - at;
            ssize_t got = pread(fd, chunk, (size_t)size, ordered_offset + sizeof header + at);
            if (got <= 0 || memcmp(bytes + at, chunk, (size_t)got) != 0) equal = 0;
            else at += got;
        }
        if (!equal) {
            ++ordered_differences;
            fprintf(stderr, "SNAPSHOT_ORDERED_DIFF %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    section, length, seen[1], at);
        }
        length = seen[1];
    }
    ordered_offset += (int64_t)sizeof header + length;
    ++ordered_sections;
}

void gt_snapshot_ordered_finish(int64_t side) {
    if (side == 1) _exit(0);
    fprintf(stderr, "SNAPSHOT_ORDERED_RESULT %" PRId64 " %" PRId64 " %" PRId64 " %d\n",
            ordered_sections, ordered_differences, ordered_offset, ordered_status);
    fclose(ordered_image);
    ordered_image = NULL;
}
