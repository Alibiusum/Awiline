#include <windows.h>
#include <d3d9.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>

namespace {

constexpr int kClientWidth = 800;
constexpr int kClientHeight = 600;
constexpr unsigned int kAutoTestPresentCount = 120;
constexpr ULONGLONG kAutoTestTimeoutMilliseconds = 20'000;
constexpr DWORD kVertexFormat = D3DFVF_XYZRHW | D3DFVF_DIFFUSE;

struct Vertex {
    float x;
    float y;
    float z;
    float rhw;
    D3DCOLOR color;
};

const char* ArchitectureName()
{
#if defined(__x86_64__) || defined(_M_X64)
    return "x86_64 / PE32+";
#elif defined(__i386__) || defined(_M_IX86)
    return "i386 / PE32";
#else
    return "unknown Windows target";
#endif
}

LRESULT CALLBACK WindowProcedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam)
{
    switch (message) {
    case WM_KEYDOWN:
        if (wparam == VK_ESCAPE) {
            DestroyWindow(window);
            return 0;
        }
        break;
    case WM_ERASEBKGND:
        return 1;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    default:
        break;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

class GameSmoke {
public:
    ~GameSmoke()
    {
        if (device_ != nullptr) {
            device_->Release();
        }
        if (direct3d_ != nullptr) {
            direct3d_->Release();
        }
        if (window_ != nullptr && IsWindow(window_)) {
            DestroyWindow(window_);
        }
        if (window_class_registered_) {
            UnregisterClassW(kWindowClassName, GetModuleHandleW(nullptr));
        }
    }

    bool Initialize()
    {
        const HINSTANCE instance = GetModuleHandleW(nullptr);
        WNDCLASSEXW window_class{};
        window_class.cbSize = sizeof(window_class);
        window_class.style = CS_HREDRAW | CS_VREDRAW | CS_OWNDC;
        window_class.lpfnWndProc = WindowProcedure;
        window_class.hInstance = instance;
        window_class.hCursor = LoadCursorW(nullptr, IDC_ARROW);
        window_class.hbrBackground = reinterpret_cast<HBRUSH>(GetStockObject(BLACK_BRUSH));
        window_class.lpszClassName = kWindowClassName;
        if (RegisterClassExW(&window_class) == 0) {
            std::fprintf(stderr, "RegisterClassExW failed: %lu\n", GetLastError());
            return false;
        }
        window_class_registered_ = true;

        RECT window_rectangle{0, 0, kClientWidth, kClientHeight};
        const DWORD window_style = WS_OVERLAPPEDWINDOW;
        if (!AdjustWindowRect(&window_rectangle, window_style, FALSE)) {
            std::fprintf(stderr, "AdjustWindowRect failed: %lu\n", GetLastError());
            return false;
        }
        window_ = CreateWindowExW(
            0,
            kWindowClassName,
            L"Awiline D3D9 Game Smoke",
            window_style,
            CW_USEDEFAULT,
            CW_USEDEFAULT,
            window_rectangle.right - window_rectangle.left,
            window_rectangle.bottom - window_rectangle.top,
            nullptr,
            nullptr,
            instance,
            nullptr);
        if (window_ == nullptr) {
            std::fprintf(stderr, "CreateWindowExW failed: %lu\n", GetLastError());
            return false;
        }
        ShowWindow(window_, SW_SHOW);
        UpdateWindow(window_);

        direct3d_ = Direct3DCreate9(D3D_SDK_VERSION);
        if (direct3d_ == nullptr) {
            std::fprintf(stderr, "Direct3DCreate9 failed\n");
            return false;
        }

        presentation_ = {};
        presentation_.Windowed = TRUE;
        presentation_.SwapEffect = D3DSWAPEFFECT_DISCARD;
        presentation_.BackBufferFormat = D3DFMT_UNKNOWN;
        presentation_.BackBufferWidth = kClientWidth;
        presentation_.BackBufferHeight = kClientHeight;
        presentation_.hDeviceWindow = window_;
        presentation_.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;

        const HRESULT create_result = direct3d_->CreateDevice(
            D3DADAPTER_DEFAULT,
            D3DDEVTYPE_HAL,
            window_,
            D3DCREATE_SOFTWARE_VERTEXPROCESSING,
            &presentation_,
            &device_);
        if (FAILED(create_result)) {
            std::fprintf(
                stderr,
                "IDirect3D9::CreateDevice failed: 0x%08lx\n",
                static_cast<unsigned long>(create_result));
            return false;
        }
        return ConfigureDevice();
    }

    int Run(bool automatic)
    {
        std::printf(
            "Awiline D3D9 smoke starting (%s, mode=%s)\n",
            ArchitectureName(),
            automatic ? "auto-test" : "interactive");
        if (!automatic) {
            std::printf("Controls: arrow keys or WASD move the player; ESC exits.\n");
        }
        std::fflush(stdout);

        const ULONGLONG start_time = GetTickCount64();
        unsigned int successful_presents = 0;
        unsigned int animation_frame = 0;
        bool running = true;
        while (running) {
            MSG message{};
            while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
                if (message.message == WM_QUIT) {
                    running = false;
                    break;
                }
                TranslateMessage(&message);
                DispatchMessageW(&message);
            }
            if (!running) {
                break;
            }

            UpdatePlayer();
            const HRESULT render_result = Render(animation_frame++);
            if (render_result == D3DERR_DEVICELOST) {
                const HRESULT cooperative = device_->TestCooperativeLevel();
                if (cooperative == D3DERR_DEVICENOTRESET) {
                    const HRESULT reset_result = device_->Reset(&presentation_);
                    if (FAILED(reset_result) || !ConfigureDevice()) {
                        std::fprintf(
                            stderr,
                            "D3D9 device reset failed: 0x%08lx\n",
                            static_cast<unsigned long>(reset_result));
                        return 5;
                    }
                }
            } else if (FAILED(render_result)) {
                std::fprintf(
                    stderr,
                    "D3D9 render/present failed: 0x%08lx\n",
                    static_cast<unsigned long>(render_result));
                return 6;
            } else {
                ++successful_presents;
            }

            if (automatic && successful_presents >= kAutoTestPresentCount) {
                std::printf(
                    "PASS: D3D9 device rendered and presented %u frames (%s)\n",
                    successful_presents,
                    ArchitectureName());
                return 0;
            }
            if (automatic
                && GetTickCount64() - start_time > kAutoTestTimeoutMilliseconds) {
                std::fprintf(
                    stderr,
                    "D3D9 auto-test timed out after %u successful presents\n",
                    successful_presents);
                return 7;
            }
            Sleep(16);
        }
        return automatic ? 8 : 0;
    }

private:
    bool ConfigureDevice()
    {
        if (device_ == nullptr) {
            return false;
        }
        const HRESULT fvf_result = device_->SetFVF(kVertexFormat);
        const HRESULT lighting_result = device_->SetRenderState(D3DRS_LIGHTING, FALSE);
        const HRESULT cull_result = device_->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
        return SUCCEEDED(fvf_result) && SUCCEEDED(lighting_result) && SUCCEEDED(cull_result);
    }

    void UpdatePlayer()
    {
        constexpr float movement = 4.0F;
        if ((GetAsyncKeyState(VK_LEFT) & 0x8000) != 0
            || (GetAsyncKeyState('A') & 0x8000) != 0) {
            player_x_ -= movement;
        }
        if ((GetAsyncKeyState(VK_RIGHT) & 0x8000) != 0
            || (GetAsyncKeyState('D') & 0x8000) != 0) {
            player_x_ += movement;
        }
        if ((GetAsyncKeyState(VK_UP) & 0x8000) != 0
            || (GetAsyncKeyState('W') & 0x8000) != 0) {
            player_y_ -= movement;
        }
        if ((GetAsyncKeyState(VK_DOWN) & 0x8000) != 0
            || (GetAsyncKeyState('S') & 0x8000) != 0) {
            player_y_ += movement;
        }
        player_x_ = std::clamp(player_x_, 0.0F, static_cast<float>(kClientWidth) - 56.0F);
        player_y_ = std::clamp(player_y_, 0.0F, static_cast<float>(kClientHeight) - 56.0F);
    }

    HRESULT DrawRectangle(
        float left,
        float top,
        float right,
        float bottom,
        D3DCOLOR color)
    {
        const Vertex vertices[]{
            {left, top, 0.0F, 1.0F, color},
            {right, top, 0.0F, 1.0F, color},
            {right, bottom, 0.0F, 1.0F, color},
            {left, top, 0.0F, 1.0F, color},
            {right, bottom, 0.0F, 1.0F, color},
            {left, bottom, 0.0F, 1.0F, color},
        };
        return device_->DrawPrimitiveUP(
            D3DPT_TRIANGLELIST,
            2,
            vertices,
            sizeof(Vertex));
    }

    HRESULT Render(unsigned int frame)
    {
        constexpr double pi = 3.14159265358979323846;
        const double phase = static_cast<double>(frame % 360) * pi / 180.0;
        const int red = static_cast<int>(30.0 + 20.0 * (std::sin(phase) + 1.0));
        const int blue = static_cast<int>(55.0 + 35.0 * (std::cos(phase * 0.7) + 1.0));
        const D3DCOLOR background = D3DCOLOR_XRGB(red, 24, blue);

        HRESULT result = device_->Clear(0, nullptr, D3DCLEAR_TARGET, background, 1.0F, 0);
        if (FAILED(result)) {
            return result;
        }
        result = device_->BeginScene();
        if (FAILED(result)) {
            return result;
        }

        result = DrawRectangle(
            player_x_,
            player_y_,
            player_x_ + 56.0F,
            player_y_ + 56.0F,
            D3DCOLOR_XRGB(80, 220, 255));
        if (SUCCEEDED(result)) {
            const float moving_x =
                350.0F + static_cast<float>(std::sin(phase * 1.8) * 240.0);
            const float moving_y =
                270.0F + static_cast<float>(std::cos(phase * 1.3) * 170.0);
            result = DrawRectangle(
                moving_x,
                moving_y,
                moving_x + 42.0F,
                moving_y + 42.0F,
                D3DCOLOR_XRGB(255, 170, 50));
        }
        if (SUCCEEDED(result)) {
            const float progress =
                static_cast<float>(frame % kAutoTestPresentCount)
                / static_cast<float>(kAutoTestPresentCount);
            result = DrawRectangle(
                20.0F,
                static_cast<float>(kClientHeight - 24),
                20.0F + 760.0F * progress,
                static_cast<float>(kClientHeight - 12),
                D3DCOLOR_XRGB(120, 255, 120));
        }

        const HRESULT end_result = device_->EndScene();
        if (FAILED(result)) {
            return result;
        }
        if (FAILED(end_result)) {
            return end_result;
        }
        return device_->Present(nullptr, nullptr, nullptr, nullptr);
    }

    static constexpr const wchar_t* kWindowClassName = L"AwilineD3D9GameSmokeWindow";

    HWND window_ = nullptr;
    IDirect3D9* direct3d_ = nullptr;
    IDirect3DDevice9* device_ = nullptr;
    D3DPRESENT_PARAMETERS presentation_{};
    float player_x_ = 100.0F;
    float player_y_ = 260.0F;
    bool window_class_registered_ = false;
};

}  // namespace

int main(int argc, char* argv[])
{
    bool automatic = false;
    for (int index = 1; index < argc; ++index) {
        if (std::strcmp(argv[index], "--auto-test") == 0) {
            automatic = true;
        } else {
            std::fprintf(stderr, "Usage: awiline_game_smoke [--auto-test]\n");
            return 2;
        }
    }

    GameSmoke game;
    if (!game.Initialize()) {
        return 3;
    }
    return game.Run(automatic);
}
