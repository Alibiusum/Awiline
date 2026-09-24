#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <cstdio>
#include <cstring>

namespace {

bool SendKey(WORD virtual_key, DWORD hold_milliseconds)
{
    INPUT down{};
    down.type = INPUT_KEYBOARD;
    down.ki.wVk = virtual_key;

    INPUT up = down;
    up.ki.dwFlags = KEYEVENTF_KEYUP;

    if (SendInput(1, &down, sizeof(INPUT)) != 1) {
        return false;
    }
    Sleep(hold_milliseconds);
    return SendInput(1, &up, sizeof(INPUT)) == 1;
}

}  // namespace

int main(int argc, char* argv[])
{
    const HWND window = FindWindowW(nullptr, L"Awiline D3D9 Game Smoke");
    if (window == nullptr) {
        std::fprintf(stderr, "Awiline D3D9 Game Smoke window not found\n");
        return 1;
    }
    SetForegroundWindow(window);
    Sleep(150);

    if (argc == 2 && std::strcmp(argv[1], "--escape") == 0) {
        return SendKey(VK_ESCAPE, 100) ? 0 : 2;
    }

    if (!SendKey('W', 450) || !SendKey(VK_RIGHT, 450)) {
        std::fprintf(stderr, "SendInput failed: %lu\n", GetLastError());
        return 2;
    }
    return 0;
}
