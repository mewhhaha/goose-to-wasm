/* Trace append cursors at actual checker frames. */
static int owner_tracking;
static void owner_enter(int stage) {
    owner_tracking = getenv("GOOSE_OWNER_TRACE") ? stage : 0;
}
static void owner_stop(void) { owner_tracking = 0; }

uint8_t gt_owner_active(void) { return owner_tracking != 0; }

void gt_owner_event(int64_t event, int64_t function, int64_t token,
                    int64_t nodes, int64_t types, int64_t symbols, int64_t scopes,
                    int64_t tokens, int64_t text, int64_t effects, int64_t frames,
                    int64_t specs, int64_t bindings, int64_t operations) {
    if (!owner_tracking) abort();
    char row[384];
    int n = snprintf(row, sizeof row, "OWN %c %" PRId64 " %" PRId64 " %" PRId64
                     " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                     " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                     owner_tracking, event, function, token, nodes, types, symbols, scopes,
                     tokens, text, effects, frames, specs, bindings, operations);
    if (n < 0 || n >= (int)sizeof row || write(STDERR_FILENO, row, (size_t)n) != n) abort();
}
