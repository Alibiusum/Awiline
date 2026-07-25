#include <stdio.h>

#if defined(_WIN64)
#define AWILINE_PE_ARCH "x86_64 / PE32+"
#elif defined(_M_IX86)
#define AWILINE_PE_ARCH "i386 / PE32"
#else
#error "Awiline PE smoke test must target x86_64 or i386 Windows"
#endif

int main(void)
{
    puts("Hello from Awiline Windows PE!");
    printf("Compile-time target: %s\n", AWILINE_PE_ARCH);
    return 0;
}
