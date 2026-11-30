typedef struct { int64_t function, root, kind; } EffectTuple;

static int compare_effect(const void *pa, const void *pb) {
    const EffectTuple *a = pa, *b = pb;
    int result = cmp_i64(a->function, b->function);
    if (!result) result = cmp_i64(a->root, b->root);
    if (!result) result = cmp_i64(a->kind, b->kind);
    return result;
}

static EffectTuple *audit_effect_rows(const uint8_t *rows, int64_t n) {
    EffectTuple *tuples = malloc(((size_t)n + 1) * sizeof *tuples);
    SPARSE_REQUIRE(tuples != NULL);
    for (int64_t i = 0; i < n; ++i, rows += 32)
        tuples[i] = (EffectTuple){cell64(rows, 0), cell64(rows, 8), cell64(rows, 16)};
    qsort(tuples, (size_t)n, sizeof *tuples, compare_effect);
    return tuples;
}

static void audit_effects(StateRows trial, OwnerRows serial) {
    SPARSE_REQUIRE(trial.width == 32 && serial.width == 32);
    EffectTuple *a = audit_effect_rows(trial.data, trial.len);
    EffectTuple *b = audit_effect_rows(serial.data, serial.len);
    int64_t i = 0, j = 0, ordinary_only = 0, projected_only = 0, same = 0;
    while (i < trial.len || j < serial.len) {
        int relative = j == serial.len ? -1 : i == trial.len ? 1 : compare_effect(a + i, b + j);
        if (!relative) {
            ++i;
            ++j;
            ++same;
            continue;
        }
        EffectTuple effect = relative < 0 ? a[i++] : b[j++];
        int64_t count = relative < 0 ? ++projected_only : ++ordinary_only;
        if (count <= 32)
            fprintf(stderr, "LIVE_EFFECT_ONLY %c %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    relative < 0 ? 'P' : 'S', effect.function, effect.root, effect.kind);
    }
    fprintf(stderr, "LIVE_EFFECT_AUDIT %" PRId64 " %" PRId64 " %" PRId64 "\n",
            same, projected_only, ordinary_only);
    free(a);
    free(b);
}
