/* SPDX-License-Identifier: MIT
 * Read-only use of unmodified Valve exports/documented ISteamClient interfaces.
 * No SteamID, ownership claims, credentials or auth-ticket requests.
 * ABI reference: ValveSoftware/Proton, steamworks_sdk_162 public headers.
 */
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define B(x) ((x) ? "true" : "false")
#define GET(module, target, name) do { FARPROC p = GetProcAddress(module, name); \
    memcpy(&(target), &p, sizeof(target)); if (!(target)) { exports_available = false; goto finish; } } while (0)
int wmain(int argc, wchar_t **argv) {
    bool discovered=false, exports_available=true, authenticated=false;
    HMODULE client_module=NULL, api=NULL;
    void *user=NULL, *client=NULL; int pipe=0, handle=0;
    DWORD client_error=0, api_error=0, registry_error=0;
    if (argc != 2) { exports_available=false; goto finish; }
    wchar_t path[32768] = {0}; DWORD size = sizeof(path);
#ifdef _WIN64
    const wchar_t *value = L"SteamClientDll64";
#else
    const wchar_t *value = L"SteamClientDll";
#endif
    registry_error = RegGetValueW(HKEY_CURRENT_USER, L"Software\\Valve\\Steam\\ActiveProcess",
                     value, RRF_RT_REG_SZ, NULL, path, &size);
    discovered = registry_error == ERROR_SUCCESS;
    if (!discovered) goto finish;
    client_module = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    client_error = client_module ? 0 : GetLastError();
    api = LoadLibraryExW(argv[1], NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    api_error = api ? 0 : GetLastError();
    if (!client_module || !api) goto finish;
    void *(*factory)(const char *, int *) = NULL;
    int (*create_pipe)(void *) = NULL, (*connect_user)(void *, int) = NULL;
    void *(*get_user)(void *, int, int, const char *) = NULL;
    bool (*logged_on)(void *) = NULL, (*release_pipe)(void *, int) = NULL;
    void (*release_user)(void *, int, int) = NULL;
    GET(client_module, factory, "CreateInterface");
    GET(api, create_pipe, "SteamAPI_ISteamClient_CreateSteamPipe");
    GET(api, connect_user, "SteamAPI_ISteamClient_ConnectToGlobalUser");
    GET(api, get_user, "SteamAPI_ISteamClient_GetISteamUser");
    GET(api, logged_on, "SteamAPI_ISteamUser_BLoggedOn");
    GET(api, release_user, "SteamAPI_ISteamClient_ReleaseUser");
    GET(api, release_pipe, "SteamAPI_ISteamClient_BReleaseSteamPipe");
    client = factory("SteamClient021", NULL);
    pipe = client ? create_pipe(client) : 0;
    handle = pipe ? connect_user(client, pipe) : 0;
    if (handle) user = get_user(client, handle, pipe, "SteamUser023");
    authenticated = user && logged_on(user);
    if (handle) release_user(client, pipe, handle);
    if (pipe) release_pipe(client, pipe);
finish:
    printf("{\"awiline_steam_status\":1,\"client_discovered\":%s,\"api_module_loaded\":%s,"
           "\"client_module_loaded\":%s,\"exports_available\":%s,\"registry_error\":%lu,"
           "\"client_load_error\":%lu,\"api_load_error\":%lu,\"CreateSteamPipe_success\":%s,"
           "\"SteamUser_available\":%s,\"logged_on\":%s}\n", B(discovered), B(api), B(client_module), B(exports_available), (unsigned long)registry_error,
           (unsigned long)client_error, (unsigned long)api_error, B(pipe), B(user), B(authenticated));
    /* Valve keeps background workers alive: let process exit release DLLs. */
    fflush(stdout);
    return authenticated ? 0 : 2;
}
