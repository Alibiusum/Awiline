#include <windows.h>
#include <stdio.h>

int main(void) {
    STARTUPINFOA startup = {0};
    PROCESS_INFORMATION child = {0};
    char command[] = "opaque.exe";
    startup.cb = sizeof(startup);
    if (!CreateProcessA(NULL, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &child)) return 44;
    WaitForSingleObject(child.hProcess, INFINITE);
    DWORD status = 0;
    GetExitCodeProcess(child.hProcess, &status);
    CloseHandle(child.hThread);
    CloseHandle(child.hProcess);
    printf("child_status=%lu\n", status);
    return 0; /* Deliberately masks child failure; Doctor must inspect loader evidence. */
}
