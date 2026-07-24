# A1 Wine Baseline

Verification date: 2026-07-25

## Build record

- Wine version: 11.0
- Official WineHQ source URL: <https://dl.winehq.org/wine/source/11.0/wine-11.0.tar.xz>
- Verified source archive SHA-256: `c07a6857933c1fc60dff5448d79f39c92481c1e9db5aa628db9d0358446e0701`
- Source path: `/Users/alibi/Documents/Awiline/.awiline-dev/sources/wine-11.0`
- Build path: `/Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-minimal`
- macOS-side build architecture: `x86_64` through Rosetta 2 on Apple Silicon
- Configured PE architectures: `i386,x86_64`
- Build result: `make -j4` completed successfully (exit status 0).

The source tree was compared against the verified official archive on the verification date and matched exactly.

### Configure command

```sh
PATH=/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/pkgconf/bin:/opt/homebrew/opt/mingw-w64/bin:$PATH CC="clang -arch x86_64" CXX="clang++ -arch x86_64" ../../sources/wine-11.0/configure --build=x86_64-apple-darwin --enable-archs=i386,x86_64 --disable-tests --with-x=no --without-alsa --without-coreaudio --without-cups --without-dbus --without-ffmpeg --without-fontconfig --without-freetype --without-gnutls --without-gphoto --without-gstreamer --without-opencl --without-opengl --without-oss --without-pcsclite --without-pulse --without-sane --without-sdl --without-usb --without-v4l2 --without-vulkan --without-wayland
```

### Intentionally disabled optional features

`tests`, X11, ALSA, CoreAudio, CUPS, D-Bus, FFmpeg, Fontconfig, FreeType, GnuTLS, gPhoto, GStreamer, OpenCL, OpenGL, OSS, PC/SC, PulseAudio, SANE, SDL, USB, V4L2, Vulkan, and Wayland.

## Runtime verification

- Successful external-test prefix: `/Users/alibi/Documents/Awiline/.awiline-dev/prefixes/terminal-baseline`
- Command: `wine cmd /c ver`
- Exact command output: `Microsoft Windows 10.0.19045`

The successful runtime test was performed in Terminal.app outside the Codex sandbox. The prefix contains the expected Wine registry files and DOS drive structure.

## Known baseline warnings

- `wineboot` eventually reported `0024:err:environ:run_wineboot boot event wait timed out`. This is a known baseline warning; it is not described as fixed.
- Within the Codex sandbox, Wine services could not bind locally and reported `wineserver: bind: Operation not permitted`. The same built runtime completed the command test in Terminal.app, where that local-binding limitation did not occur.
