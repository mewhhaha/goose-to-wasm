static int64_t direct_option_id(const char *text, char **end) {
    errno = 0;
    const int64_t result = strtoll(text, end, 10);
    SPARSE_REQUIRE(*end != text && !errno && result >= 0);
    return result;
}

static void direct_configure_demand(void) {
    const char *target = getenv("GOOSE_NATIVE_DIRECT_DEMAND");
    if (target) {
        char *end;
        direct_demand_call = direct_option_id(target, &end);
        SPARSE_REQUIRE(*end == ':');
        direct_demand_body = direct_option_id(end + 1, &end);
        SPARSE_REQUIRE(!*end);
    }
    const char *setting = getenv("GOOSE_NATIVE_DIRECT_PREREQUISITES");
    if (!setting) return;
    while (*setting) {
        SPARSE_REQUIRE(direct_prerequisite_count < DELTA_COUNT(direct_prerequisites));
        char *end;
        direct_prerequisites[direct_prerequisite_count++] = direct_option_id(setting, &end);
        if (!*end) break;
        SPARSE_REQUIRE(*end == ',' && end[1]);
        setting = end + 1;
    }
}
