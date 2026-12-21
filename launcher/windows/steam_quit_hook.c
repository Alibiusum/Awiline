/* SPDX-License-Identifier: MIT
 * Awiline-owned, thread-scoped observation of Wine's Dock Quit translation.
 * No Steam API calls, input synthesis, process killing, or authentication logic.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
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

__declspec(dllexport) LRESULT CALLBACK AwilineSteamQuitHook(int code, WPARAM wparam, LPARAM lparam)
{
    if (code >= 0) {
        const CWPSTRUCT *message = (const CWPSTRUCT *)lparam;
        if(message->message==WM_QUERYENDSESSION || message->message==WM_ENDSESSION) {
            quit_trace("session-message",message->message);
            quit_trace("session-flags",(DWORD)message->lParam);
        }
        if (message->message == WM_ENDSESSION && message->wParam && message->lParam == 0) {
            wchar_t name[96];
            swprintf(name, 96, L"Local\\AwilineSteamDockQuit-%lu", GetCurrentProcessId());
            HANDLE event = OpenEventW(EVENT_MODIFY_STATE, FALSE, name);
            quit_trace("event-open",event ? 1 : GetLastError());
            if (event) { SetEvent(event); CloseHandle(event); }
        }
    }
    return CallNextHookEx(NULL, code, wparam, lparam);
}
