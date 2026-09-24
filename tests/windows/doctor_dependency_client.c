#include <stdio.h>
#include <windows.h>
#ifdef DYNAMIC_COMPONENT
int main(void) {
    HMODULE module = LoadLibraryA(DYNAMIC_COMPONENT);
    if (!module) {
        fprintf(stderr, "LoadLibrary(\"%s\") failed: %lu\n", DYNAMIC_COMPONENT, GetLastError());
        return 42;
    }
    int (*transform)(int) = (int (*)(int))GetProcAddress(module, "transform");
    if (!transform) return 43;
    printf("%d\n", transform(11));
    FreeLibrary(module);
    return 0;
}
#else
__declspec(dllimport) int transform(int);
int main(void) { printf("%d\n", transform(11)); return 0; }
#endif
