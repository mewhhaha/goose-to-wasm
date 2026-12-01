static int32_t captured_event(const OwnedTape *tape, int64_t function, int category) {
    int32_t match = -1;
    for (int32_t i = 0; i < tape->count; ++i) {
        const OwnedEvent *entry = &tape->events[i];
        if (entry->function != function || entry->category != category) continue;
        if (match >= 0) return -1;
        match = i;
    }
    return match;
}

/* Once the capture tree has established the ordered closure identity, its
 * preparation and completed body can use the normal exclusive-span matcher.
 * Children remain responsible for their own allocations. */
static void captured_owner_spans(int64_t worker, int64_t ordered,
                                 bool *node_usage, bool *scope_usage) {
    const OwnedTape *w = &owned->side[WORKER], *p = &owned->side[PREDECESSOR];
    const int categories[] = {11, 1};
    for (size_t i = 0; i < sizeof categories / sizeof *categories; ++i) {
        int32_t wi = captured_event(w, worker, categories[i]);
        int32_t pi = captured_event(p, ordered, categories[i]);
        if (wi < 0 || pi < 0) continue;
        for (int domain = 0; domain < O_COUNT; ++domain) {
            OwnedMap *m = &native_maps[domain];
            OwnerSpan a = owner_span(w, wi, domain), b = owner_span(p, pi, domain);
            int64_t length = span_length(a, m->first, m->wlen);
            if (length <= 0 || length != span_length(b, m->first, m->plen)) continue;
            bool *existing = domain == O_NODES ? node_usage :
                             domain == O_SCOPES ? scope_usage : NULL;
            bool *used = existing ? existing : live_prior_usage(m);
            if (assign_span(m, used, a, b, length, false)) {
                SPARSE_REQUIRE(assign_span(m, used, a, b, length, true));
                fprintf(stderr, "LIVE_PREP_CAPTURE_SPAN %" PRId64 " %" PRId64 " %d %d %" PRId64 "\n",
                        worker, ordered, categories[i], domain, length);
            }
            if (!existing) free(used);
        }
    }
}
