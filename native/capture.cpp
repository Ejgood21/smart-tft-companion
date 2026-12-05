// A consent-based Windows Graphics Capture frame source. Stdout is a binary pipe.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <shobjidl_core.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <algorithm>
#include <cstdio>
#include <cstdint>
#include <cwchar>
#include <fcntl.h>
#include <io.h>

using namespace winrt;
using winrt::Windows::Graphics::SizeInt32;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;

namespace {
constexpr UINT capture_closed = WM_APP + 1;
constexpr UINT_PTR capture_timer = 1;
constexpr uint64_t max_pixels = 16'000'000;

bool report(char const* message) {
    return std::puts(message) >= 0 && std::fflush(stdout) == 0;
}

struct CaptureController {
    HWND window{};
    GraphicsCaptureItem item{nullptr};
    Direct3D11CaptureFramePool pool{nullptr};
    GraphicsCaptureSession session{nullptr};
    IDirect3DDevice device{nullptr};
    com_ptr<ID3D11Device> d3d;
    com_ptr<ID3D11DeviceContext> context;
    com_ptr<ID3D11Texture2D> staging;
    SizeInt32 size{};
    event_token closed_token{};
    bool fast{};

    bool update_interval() {
        auto input = GetStdHandle(STD_INPUT_HANDLE);
        DWORD available{};
        if (!PeekNamedPipe(input, nullptr, 0, nullptr, &available, nullptr)) return false;
        if (available == 0) return true;
        char commands[16]{};
        DWORD read{};
        if (!ReadFile(input, commands, std::min(available, DWORD(sizeof commands)), &read, nullptr)) return false;
        if (read != 0 && (commands[read - 1] == 'F' || commands[read - 1] == 'N')) {
            fast = commands[read - 1] == 'F';
            return SetTimer(window, capture_timer, fast ? 220 : 650, nullptr) != 0;
        }
        return true;
    }

    ~CaptureController() {
        if (item && closed_token.value) item.Closed(closed_token);
        if (session) session.Close();
        if (pool) pool.Close();
    }

    void start(GraphicsCaptureItem const& selected) {
        UINT flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
        HRESULT result = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags,
            nullptr, 0, D3D11_SDK_VERSION, d3d.put(), nullptr, context.put());
        if (FAILED(result)) {
            d3d = nullptr;
            context = nullptr;
            check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags,
                nullptr, 0, D3D11_SDK_VERSION, d3d.put(), nullptr, context.put()));
        }
        com_ptr<::IInspectable> inspectable;
        check_hresult(CreateDirect3D11DeviceFromDXGIDevice(d3d.as<IDXGIDevice>().get(), inspectable.put()));
        device = inspectable.as<IDirect3DDevice>();
        item = selected;
        size = item.Size();
        validate_size(size);
        pool = Direct3D11CaptureFramePool::CreateFreeThreaded(
            device, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
        session = pool.CreateCaptureSession(item);
        closed_token = item.Closed([owner = window](auto&&, auto&&) {
            PostMessageW(owner, capture_closed, 0, 0);
        });
        session.StartCapture();
    }

    static void validate_size(SizeInt32 dimensions) {
        if (dimensions.Width < 1 || dimensions.Height < 1 ||
            uint64_t(dimensions.Width) * dimensions.Height > max_pixels) {
            throw hresult_error(E_INVALIDARG, L"Unsupported capture dimensions");
        }
    }

    bool sample() {
        auto frame = pool.TryGetNextFrame();
        if (!frame) return true;
        if (auto newer = pool.TryGetNextFrame()) {
            frame.Close();
            frame = newer;
        }
        auto dimensions = frame.ContentSize();
        if (dimensions.Width != size.Width || dimensions.Height != size.Height) {
            validate_size(dimensions);
            frame.Close();
            staging = nullptr;
            size = dimensions;
            pool.Recreate(device, DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
            return true;
        }

        auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        com_ptr<ID3D11Texture2D> pixels;
        check_hresult(access->GetInterface(guid_of<ID3D11Texture2D>(), pixels.put_void()));
        if (!staging) {
            D3D11_TEXTURE2D_DESC description{};
            pixels->GetDesc(&description);
            description.Usage = D3D11_USAGE_STAGING;
            description.BindFlags = 0;
            description.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
            description.MiscFlags = 0;
            check_hresult(d3d->CreateTexture2D(&description, nullptr, staging.put()));
        }

        context->CopyResource(staging.get(), pixels.get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
        const auto ticks = frame.SystemRelativeTime().count();
        bool okay = std::printf("FRAME %d %d %lld\n", size.Width, size.Height,
            static_cast<long long>(ticks)) > 0;
        auto bytes = static_cast<unsigned char const*>(mapped.pData);
        size_t row_bytes = size.Width * 4u;
        for (int row = 0; okay && row < size.Height; ++row) {
            okay = std::fwrite(bytes + size_t(row) * mapped.RowPitch, 1, row_bytes, stdout) == row_bytes;
        }
        context->Unmap(staging.get(), 0);
        return okay && std::fflush(stdout) == 0;
    }
};

fire_and_forget pick(CaptureController& capture) {
    try {
        if (!GraphicsCaptureSession::IsSupported()) {
            report("UNSUPPORTED");
            PostMessageW(capture.window, WM_CLOSE, 0, 0);
            co_return;
        }
        GraphicsCapturePicker picker;
        check_hresult(picker.as<IInitializeWithWindow>()->Initialize(capture.window));
        auto selected = co_await picker.PickSingleItemAsync();
        if (!selected) {
            report("DECLINED");
            PostMessageW(capture.window, WM_CLOSE, 0, 0);
            co_return;
        }
        capture.start(selected);
        report("CAPTURING");
        ShowWindow(capture.window, SW_HIDE);
    } catch (...) {
        report("ERROR");
        PostMessageW(capture.window, WM_CLOSE, 0, 0);
    }
}

LRESULT CALLBACK window_proc(HWND hwnd, UINT message, WPARAM word, LPARAM parameter) {
    auto capture = reinterpret_cast<CaptureController*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
    if (message == WM_TIMER && capture) {
        if (!capture->update_interval()) {
            DestroyWindow(hwnd);
            return 0;
        }
        try {
            if (capture->pool && !capture->sample()) DestroyWindow(hwnd);
        } catch (...) {
            report("ERROR");
            DestroyWindow(hwnd);
        }
        return 0;
    }
    if (message == capture_closed) {
        report("ENDED");
        DestroyWindow(hwnd);
        return 0;
    }
    if (message == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, message, word, parameter);
}
}  // namespace

int wmain(int argc, wchar_t* argv[]) {
    if (argc == 2 && std::wcscmp(argv[1], L"--self-test") == 0) return 0;
    _setmode(_fileno(stdout), _O_BINARY);
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    try {
        init_apartment(apartment_type::single_threaded);
        CaptureController controller;
        auto instance = GetModuleHandleW(nullptr);
        WNDCLASSW window_class{};
        window_class.lpfnWndProc = window_proc;
        window_class.hInstance = instance;
        window_class.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_WINDOW + 1);
        window_class.lpszClassName = L"SmartTFTCaptureOwner";
        check_bool(RegisterClassW(&window_class));
        controller.window = CreateWindowExW(0, window_class.lpszClassName, L"Choose your TFT window",
            WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU, CW_USEDEFAULT, CW_USEDEFAULT, 400, 100,
            nullptr, nullptr, instance, nullptr);
        check_bool(controller.window != nullptr);
        SetWindowLongPtrW(controller.window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&controller));
        check_bool(SetTimer(controller.window, capture_timer, 650, nullptr));
        ShowWindow(controller.window, SW_SHOW);
        SetForegroundWindow(controller.window);
        report("PICKING");
        pick(controller);

        MSG message{};
        while (GetMessageW(&message, nullptr, 0, 0) > 0) {
            TranslateMessage(&message);
            DispatchMessageW(&message);
        }
        return 0;
    } catch (...) {
        report("ERROR");
        return 1;
    }
}
