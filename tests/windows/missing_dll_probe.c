#include <windows.h>
#include <stdio.h>

int main(void)
{
    HMODULE module = LoadLibraryA("awiline_doctor_nonexistent_dependency.dll");
    if (module) {
        FreeLibrary(module);
        return 0;
    }
    fprintf(stderr, "missing_dll_probe: LoadLibrary failed with %lu\n", GetLastError());
    return 42;
}
