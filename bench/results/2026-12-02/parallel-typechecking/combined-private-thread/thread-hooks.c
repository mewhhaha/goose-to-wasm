/* The worker's Program and Checker arrays belong to its own thread.
 * Route the generated callbacks through that thread's experiment state. */
#define CHECKER_HOOK(type, name, args, values) \
    static type name args { \
        return first_delta_child ? first_##name values : pair_##name values; \
    }
#define CHECKER_EVENT(name, args, values) \
    static void name args { \
        if (first_delta_child) first_##name values; \
        else pair_##name values; \
    }

CHECKER_EVENT(cycle_check, (GRef p, GRef c, int64_t fn, int edge), (p, c, fn, edge))
CHECKER_HOOK(bool, prepare_root_before, (GRef c, int64_t fn), (c, fn))
CHECKER_EVENT(prepare_root_after, (GRef c, uint64_t start), (c, start))
CHECKER_EVENT(prepare_root_watch, (GRef c, int64_t value, int64_t head), (c, value, head))
CHECKER_HOOK(int64_t, prepare_add_root_head, (int64_t base, GRef c, int64_t value), (base, c, value))
CHECKER_HOOK(int64_t, prepare_copy_root_head, (GRef c, int64_t source, int64_t head), (c, source, head))
CHECKER_EVENT(pull_prepare_prefix, (GRef c, int64_t value), (c, value))
CHECKER_EVENT(supply_prepare_symbol_prefix, (GRef c, int64_t fn), (c, fn))
CHECKER_HOOK(bool, replay_skip_body, (GRef p, GRef c, int64_t fn), (p, c, fn))
CHECKER_HOOK(int64_t, sibling_route, (int64_t token, int64_t fn, GRef p, GRef c), (token, fn, p, c))
CHECKER_HOOK(int64_t, sibling_shape_limit, (int64_t fn, bool symbol), (fn, symbol))
CHECKER_HOOK(g_t1, sibling_install_result, (int64_t base, GRef p, GRef c, int64_t fn, int64_t route),
             (base, p, c, fn, route))
CHECKER_EVENT(sibling_publish_result,
              (int64_t base, GRef p, GRef c, int64_t fn,
               int64_t diagnostics, int64_t warnings, int64_t route),
              (base, p, c, fn, diagnostics, warnings, route))

#undef CHECKER_HOOK
#undef CHECKER_EVENT

void combined_checkout_prime(void) {
    first_checkout_prime_start();
}
