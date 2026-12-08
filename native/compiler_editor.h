/* Preserve stdin/stdout for upstream's formatter and LSP transport. */
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <wchar.h>
#else
#include <unistd.h>
#endif
static int64_t g_editor_tool(void) {
    const char *exe = getenv("GOOSE_UPSTREAM");
    if (!exe || !*exe) exe = "goose";
    if (getenv("GOOSEW_EDITOR_CHILD")) {
        fputs("goosew: GOOSE_UPSTREAM must name the upstream Goose executable\n", stderr);
        return 2;
    }
#ifdef _WIN32
    /* Keep the caller's original quoted option/file arguments. Only the
       first two words (executable and subcommand) are replaced. */
    const wchar_t *rest = GetCommandLineW();
    for (int i = 0; i < 2; i++) {
        while (*rest == L' ' || *rest == L'\t') rest++;
        int quoted = 0;
        while (*rest && (quoted || (*rest != L' ' && *rest != L'\t'))) {
            if (*rest++ == L'"') quoted = !quoted;
        }
    }
    wchar_t tool[32768];
    DWORD length = GetEnvironmentVariableW(L"GOOSE_UPSTREAM", tool, 32768);
    if (!length) wcscpy(tool, L"goose");
    if (length >= 32768 || wcschr(tool, L'"')) return 2;
    const wchar_t *verb = !strcmp(g_argv[1], "lsp") ? L"lsp" : L"format";
    size_t count = wcslen(tool) + wcslen(rest) + 12;
    wchar_t *cmd = calloc(count, sizeof(*cmd));
    if (!cmd) return 1;
    swprintf(cmd, count, L"\"%ls\" %ls%ls", tool, verb, rest);
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof(si);
    SetEnvironmentVariableW(L"GOOSEW_EDITOR_CHILD", L"1");
    BOOL ok = CreateProcessW(NULL, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi);
    free(cmd);
    if (ok) {
        DWORD code = 1;
        WaitForSingleObject(pi.hProcess, INFINITE);
        GetExitCodeProcess(pi.hProcess, &code);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return code;
    }
#else
    if (setenv("GOOSEW_EDITOR_CHILD", "1", 1) < 0) return 1;
    g_argv[0] = (char *)exe;
    if (!strcmp(g_argv[1], "fmt")) g_argv[1] = "format";
    execvp(exe, g_argv);
#endif
    fputs("goosew: install upstream goose on PATH or set GOOSE_UPSTREAM to its executable\n", stderr);
    return 127;
}
