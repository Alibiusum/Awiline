/* Harmless bounded-launch fixture: no network, installers or host APIs. */
#include <stdio.h>
#include <windows.h>

int main(void)
{
    FILE *state = fopen("baseline-owned-state.txt", "wb");
    if (!state) return 41;
    fputs("owned diagnostic state\n", state);
    fclose(state);
    puts("AWILINE_BASELINE_WAIT_READY");
    fflush(stdout);
    Sleep(60000);
    return 0;
}
