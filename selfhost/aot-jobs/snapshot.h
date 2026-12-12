/* One emitter per single-shot compiler process. The sender waits until all
   flat tables are resident in the worker's own regions. A contained failure
   also releases the sender, even during argument initialization. */
static GPoolMutex snapshot_lock;
static GPoolCond snapshot_cv;
static int snapshot_copied;

static void snapshot_done(void) {
    g_cp_mutex_lock(&snapshot_lock);
    snapshot_copied = 1;
    g_cp_cond_broadcast(&snapshot_cv);
    g_cp_mutex_unlock(&snapshot_lock);
}

static void snapshot_release(void) {
    snapshot_done();
    g_worker_release();
}

static int64_t snapshot_start(void (*entry)(uint8_t *), const void *packet,
                              int64_t len, int contained) {
    g_cp_mutex_init(&snapshot_lock);
    g_cp_cond_init(&snapshot_cv);
    int64_t tid = gs_thread_start(g_worker_run, snapshot_release, entry, packet, len, contained);
    g_cp_mutex_lock(&snapshot_lock);
    while (!snapshot_copied) g_cp_cond_wait(&snapshot_cv, &snapshot_lock);
    g_cp_mutex_unlock(&snapshot_lock);
    return tid;
}
