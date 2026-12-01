/* The maps are fixed at this point. Appended-row relocation only
   reads the published packet while the coordinator stages prefix edits. */
static void *stage_append_worker(void *elapsed) {
    const uint64_t start = delta_ns();
    stage_allocation_projection();
    *(uint64_t *)elapsed = delta_ns() - start;
    return NULL;
}

static void stage_build_payload(GRef p, GRef c) {
    const bool project = getenv("GOOSE_NATIVE_ALLOC_PROJECT_ROWS") != NULL;
    const bool concurrent = project && getenv("GOOSE_NATIVE_ALLOC_PARALLEL_STAGE");
    pthread_t writer;
    uint64_t appends_ns = 0;
    const uint64_t start = delta_ns();
    const bool started = concurrent && pthread_create(&writer, NULL, stage_append_worker, &appends_ns) == 0;
    if (project && !started) stage_append_worker(&appends_ns);
    const uint64_t before_prefix = delta_ns();
    if (build_node_base) stage_node_patches(p, c);
    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) stage_text_projection(p, c);
    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections();
    const uint64_t prefix_ns = delta_ns() - before_prefix;
    if (started) SPARSE_REQUIRE(pthread_join(writer, NULL) == 0);
    fprintf(stderr, "LIVE_BUILD_PAYLOAD_TIME %d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            started, appends_ns, prefix_ns, delta_ns() - start);
}
