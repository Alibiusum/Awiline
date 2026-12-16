/* SPDX-License-Identifier: MIT
 * Narrow adaptation of notpop/steam-on-m1-wine's MIT wrapper, commit
 * 540037ef96a3aa8f0bfee95d44e084d5402322a0. See STEAM_WEBHELPER_LICENSE.
 * Only prepends two CEF arguments, preserving the original command tail,
 * environment, working directory, and exit status. A clean primary CEF exit
 * requests graceful exit of its verified Steam client only on a targeted
 * WM_ENDSESSION signal (Dock Quit), never merely because CEF exited.
 * No Steam/API emulation and no forced game/server termination.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#include <stdlib.h>
#include <wchar.h>
#include <stdio.h>

/* Temporary lifecycle diagnostics; no arguments, account data or input contents. */
static void quit_trace(const char *label, DWORD value)
{
    wchar_t path[32768];
    DWORD length=GetTempPathW(32700,path);
    if (!length || length>=32700) return;
    wcscat(path,L"awiline-steam-dock-quit.log");
    HANDLE file=CreateFileW(path,FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(file==INVALID_HANDLE_VALUE) return;
    LARGE_INTEGER size;
    if(GetFileSizeEx(file,&size) && size.QuadPart<65536) {
        char line[256];DWORD written;
        int count=snprintf(line,sizeof(line),"%llu pid=%lu tid=%lu %s %lu\r\n",GetTickCount64(),GetCurrentProcessId(),GetCurrentThreadId(),label,value);
        if(count>0)WriteFile(file,line,(DWORD)count,&written,NULL);
    }
    CloseHandle(file);
}
#include <string.h>

/* Retain and validate the original process; shutdown itself uses Steam IPC
 * in this Wine prefix, not a forced PID termination. */
static HANDLE primary_steam(const wchar_t *helper, wchar_t *steam, DWORD cap)
{
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    DWORD pid = 0;
    BOOL worker = FALSE;
    if (!argv) return NULL;
    for (int i = 1; i < argc; ++i) {
        if (!wcsncmp(argv[i], L"--type=", 7) || !wcscmp(argv[i], L"--type")) worker = TRUE;
        if (!wcsncmp(argv[i], L"-steampid=", 10)) {
            wchar_t *end;
            unsigned long value = wcstoul(argv[i] + 10, &end, 10);
            if (argv[i][10] && !*end && value) pid = value;
        }
    }
    LocalFree(argv);
    if (worker || !pid || wcslen(helper) + 1 > cap) return NULL;
    wcscpy(steam, helper);
    for (int i = 0; i < 4; ++i) {
        wchar_t *slash = wcsrchr(steam, L'\\');
        if (!slash) return NULL;
        *slash = 0;
    }
    if (wcslen(steam) + wcslen(L"\\steam.exe") + 1 > cap) return NULL;
    wcscat(steam, L"\\steam.exe");
    HANDLE process = OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!process) return NULL;
    wchar_t *image = calloc(cap, sizeof(*image));
    DWORD size = cap;
    BOOL matched = image && QueryFullProcessImageNameW(process, 0, image, &size)
        && !_wcsicmp(image, steam);
    free(image);
    if (!matched) { CloseHandle(process); return NULL; }
    return process;
}

static void graceful_steam_exit(HANDLE original, const wchar_t *steam)
{
    quit_trace("shutdown-original-state",original ? WaitForSingleObject(original,0) : 999);
    if (!original || WaitForSingleObject(original, 0) != WAIT_TIMEOUT) return;
    size_t count = wcslen(steam) + 32;
    wchar_t *command = calloc(count, sizeof(*command));
    if (!command) return;
    swprintf(command, count, L"\"%ls\" -shutdown -ifrunning", steam);
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof(si);
    if (CreateProcessW(steam, command, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                       NULL, NULL, &si, &pi)) {
        /* Valve handles game/session prompts. Never kill Steam or Wine here. */
        quit_trace("shutdown-created",pi.dwProcessId);
        quit_trace("shutdown-wait",WaitForSingleObject(pi.hProcess, 10000));
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    }
    free(command);
}

static void wait_for_helper(PROCESS_INFORMATION *child, HANDLE original, const wchar_t *steam,
                            const wchar_t *hook_path)
{
    quit_trace("wait-original", original ? 1 : 0);
    if (!original) { WaitForSingleObject(child->hProcess, INFINITE); return; }
    HMODULE module = LoadLibraryW(hook_path);
    HOOKPROC callback = NULL;
    if (module) {
        FARPROC symbol = GetProcAddress(module, "AwilineSteamQuitHook");
        _Static_assert(sizeof(symbol) == sizeof(callback), "Windows callback pointer size");
        memcpy(&callback, &symbol, sizeof(callback));
    }
    wchar_t name[96];
    swprintf(name, 96, L"Local\\AwilineSteamDockQuit-%lu", child->dwProcessId);
    SetLastError(ERROR_SUCCESS);
    HANDLE quit = callback ? CreateEventW(NULL, TRUE, FALSE, name) : NULL;
    if (quit && GetLastError() == ERROR_ALREADY_EXISTS) { CloseHandle(quit); quit = NULL; }
    HHOOK hook = NULL;
    if (quit) {
        ULONGLONG deadline = GetTickCount64() + 30000;
        while (!hook && GetTickCount64() < deadline && WaitForSingleObject(child->hProcess, 0) == WAIT_TIMEOUT) {
            hook = SetWindowsHookExW(WH_CALLWNDPROC, callback, module, child->dwThreadId);
            if (!hook) Sleep(50);
        }
    }
    quit_trace("hook-installed",hook ? child->dwThreadId : GetLastError());
    BOOL requested = FALSE;
    if (hook) {
        HANDLE handles[] = {quit, child->hProcess};
        DWORD wait = WaitForMultipleObjects(2, handles, FALSE, INFINITE);
        quit_trace("wait-result",wait);
        if (wait == WAIT_OBJECT_0 || WaitForSingleObject(quit, 0) == WAIT_OBJECT_0) {
            graceful_steam_exit(original, steam);
            requested = TRUE;
        }
    }
    WaitForSingleObject(child->hProcess, INFINITE);
    if (hook && !requested && WaitForSingleObject(quit, 0) == WAIT_OBJECT_0)
        graceful_steam_exit(original, steam);
    if (hook) UnhookWindowsHookEx(hook);
    if (quit) CloseHandle(quit);
    if (module) FreeLibrary(module);
}

int wmain(void)
{
    const DWORD path_cap = 32768;
    const wchar_t flags[] = L" --disable-gpu --single-process ";
    const wchar_t backup[] = L"steamwebhelper_valve_original.exe";
    const wchar_t hook_name[] = L"awiline-steam-quit-hook.dll";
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
    wchar_t *steam = calloc(path_cap, sizeof(*steam));
    HANDLE original = steam ? primary_steam(real, steam, path_cap) : NULL;
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof(si);
    wchar_t *hook_path = calloc(path_cap, sizeof(*hook_path));
    if (hook_path) {
        wcscpy(hook_path, real);
        wchar_t *hook_slash = wcsrchr(hook_path, L'\\');
        if (hook_slash && (size_t)(hook_slash-hook_path+1)+wcslen(hook_name)<path_cap)
            wcscpy(hook_slash+1, hook_name);
        else { free(hook_path); hook_path = NULL; }
    }
    BOOL started = CreateProcessW(real, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi);
    free(cmd); free(real);
    if (!started) { if (original) CloseHandle(original); free(steam); free(hook_path); return 1; }
    DWORD exit_code = 1;
    wait_for_helper(&pi, hook_path ? original : NULL, steam, hook_path);
    GetExitCodeProcess(pi.hProcess, &exit_code);
    quit_trace("helper-exit",exit_code);
    free(hook_path);
    if (original) CloseHandle(original);
    free(steam);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return (int)exit_code;
}
