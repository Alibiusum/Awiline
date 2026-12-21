/* Awiline-owned lifecycle fixture. No Steam API/authentication implementation. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#include <wchar.h>
#include <stdlib.h>

#if defined(FIXTURE_STEAM)
int wmain(int argc, wchar_t **argv)
{
    wchar_t name[128];
    if (!GetEnvironmentVariableW(L"AWILINE_TEST_EVENT",name,128)) return 2;
    HANDLE event=OpenEventW(SYNCHRONIZE|EVENT_MODIFY_STATE,FALSE,name);
    if (!event) return 3;
    if (argc>1 && !wcscmp(argv[1],L"-shutdown")) SetEvent(event);
    else WaitForSingleObject(event,15000);
    CloseHandle(event);
    return 0;
}
#elif defined(FIXTURE_HELPER)
int wmain(void)
{
    const wchar_t *value=wcsstr(GetCommandLineW(),L"--fixture-exit=");
    if (wcsstr(GetCommandLineW(),L"--fixture-end-session")) {
        HWND window=CreateWindowExW(0,L"STATIC",L"Awiline quit fixture",WS_POPUP,0,0,1,1,NULL,NULL,GetModuleHandleW(NULL),NULL);
        if (!window) return 81;
        Sleep(1000);
        SendMessageW(window,WM_ENDSESSION,TRUE,0);
        DestroyWindow(window);
    }
    return value ? _wtoi(value+15) : 0;
}
#else
static BOOL spawn(const wchar_t *file,wchar_t *command,PROCESS_INFORMATION *process)
{
    STARTUPINFOW startup={0};startup.cb=sizeof(startup);
    return CreateProcessW(file,command,NULL,NULL,FALSE,0,NULL,NULL,&startup,process);
}
int wmain(void)
{
    wchar_t root[MAX_PATH],steam[MAX_PATH],other[MAX_PATH],wrapper[MAX_PATH];
    GetModuleFileNameW(NULL,root,MAX_PATH);*wcsrchr(root,L'\\')=0;
    swprintf(steam,MAX_PATH,L"%ls\\Steam\\steam.exe",root);
    swprintf(other,MAX_PATH,L"%ls\\Steam\\other.exe",root);
    swprintf(wrapper,MAX_PATH,L"%ls\\Steam\\bin\\cef\\cef.win64\\steamwebhelper.exe",root);
    for (int test=0;test<5;++test) {
        wchar_t name[128],command[2048];
        swprintf(name,128,L"Local\\AwilineDockQuit-%lu-%d",GetCurrentProcessId(),test);
        SetEnvironmentVariableW(L"AWILINE_TEST_EVENT",name);
        HANDLE event=CreateEventW(NULL,TRUE,FALSE,name);
        const wchar_t *client=test==3 ? other : steam;
        PROCESS_INFORMATION core={0},helper={0};
        swprintf(command,2048,L"\"%ls\"",client);
        if (!spawn(client,command,&core)) return 10+test;
        swprintf(command,2048,L"\"%ls\" -steampid=%lu --fixture-exit=%d %ls %ls",wrapper,
                 core.dwProcessId,test==1 ? 7 : 0,test==2 ? L"--type=renderer" : L"",(test==0 || test==2 || test==3) ? L"--fixture-end-session" : L"");
        if (!spawn(wrapper,command,&helper)) return 20+test;
        if (WaitForSingleObject(helper.hProcess,12000)!=WAIT_OBJECT_0) return 30+test;
        DWORD exit_code=99;GetExitCodeProcess(helper.hProcess,&exit_code);
        BOOL stopped=WaitForSingleObject(core.hProcess,750)==WAIT_OBJECT_0;
        BOOL passed=exit_code==(test==1 ? 7UL : 0UL) && stopped==(test==0);
        if (!stopped) {SetEvent(event);WaitForSingleObject(core.hProcess,3000);}
        CloseHandle(helper.hThread);CloseHandle(helper.hProcess);
        CloseHandle(core.hThread);CloseHandle(core.hProcess);CloseHandle(event);
        if (!passed) {printf("FAIL case %d exit %lu stopped %d\n",test,exit_code,stopped);return 40+test;}
        printf("PASS case %d: %s\n",test,test==0 ? "Dock end-session requests client shutdown" : test==1 ? "crash preserves client and exit code" : test==2 ? "worker exit preserves client" : test==3 ? "wrong client identity is rejected" : "planned clean helper restart preserves client");
    }
    return 0;
}
#endif
