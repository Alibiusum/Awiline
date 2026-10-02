/* SPDX-License-Identifier: MIT
 * Narrow adaptation of notpop/steam-on-m1-wine's MIT wrapper, commit
 * 540037ef96a3aa8f0bfee95d44e084d5402322a0. See STEAM_WEBHELPER_LICENSE.
 * Only prepends two CEF arguments, preserving the original command tail,
 * environment, working directory, and exit status. No Steam/API emulation.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdlib.h>
#include <wchar.h>

int wmain(void)
{
    const DWORD path_cap = 32768;
    const wchar_t flags[] = L" --disable-gpu --single-process ";
    const wchar_t backup[] = L"steamwebhelper_valve_original.exe";
    wchar_t *real = calloc(path_cap, sizeof(*real));
    if (!real) return 1;
    DWORD len = GetModuleFileNameW(NULL, real, path_cap);
    if (!len || len >= path_cap) { free(real); return 1; }
    wchar_t *slash = wcsrchr(real, L'\\');
    if (!slash || (size_t)(slash - real + 1) + wcslen(backup) >= path_cap) {
        free(real); return 1;
    }
    wcscpy(slash + 1, backup);
    const wchar_t *tail = GetCommandLineW();
    int quoted = 0;
    while (*tail) {
        if (*tail == L'"') quoted = !quoted;
        else if (!quoted && (*tail == L' ' || *tail == L'\t')) break;
        ++tail;
    }
    while (*tail == L' ' || *tail == L'\t') ++tail;
    size_t cap = wcslen(real) + wcslen(flags) + wcslen(tail) + 3;
    if (cap > 32767) { free(real); return 1; }
    wchar_t *cmd = calloc(cap, sizeof(*cmd));
    if (!cmd) { free(real); return 1; }
    wcscpy(cmd, L"\""); wcscat(cmd, real); wcscat(cmd, L"\"");
    wcscat(cmd, flags); wcscat(cmd, tail);
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof(si);
    BOOL started = CreateProcessW(real, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi);
    free(cmd); free(real);
    if (!started) return 1;
    DWORD exit_code = 1;
    if (WaitForSingleObject(pi.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(pi.hProcess, &exit_code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return (int)exit_code;
}
