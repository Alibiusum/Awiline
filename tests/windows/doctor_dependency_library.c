/* Controlled dependency provider; project-owned test code, no external library. */
#include <windows.h>
__declspec(dllexport) int transform(int value) { return value * 3 + 7; }
