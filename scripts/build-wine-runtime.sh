#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"

archive="${repo_root}/.awiline-dev/cache/wine-11.0.tar.xz"
source_dir="${repo_root}/.awiline-dev/sources/wine-11.0-rosetta"
build_dir="${repo_root}/.awiline-dev/build/wine-11.0-rosetta"
patch_file="${repo_root}/patches/wine/11.0/20760-wow64cpu-rosetta2-thunks.patch"

expected_archive_sha256="c07a6857933c1fc60dff5448d79f39c92481c1e9db5aa628db9d0358446e0701"
expected_patched_cpu_sha256="9c1ecacf5149ad5cd0d556e5a5da75147adc9d58e9cc6a37b5037cf127ff4b90"

for required in shasum tar patch make clang clang++; do
    command -v "${required}" >/dev/null || {
        printf 'Missing required existing tool: %s\n' "${required}" >&2
        exit 1
    }
done

test -f "${archive}" || {
    printf 'Missing verified Wine source archive: %s\n' "${archive}" >&2
    exit 1
}
test -f "${patch_file}" || {
    printf 'Missing Rosetta2 thunk patch: %s\n' "${patch_file}" >&2
    exit 1
}

actual_archive_sha256="$(shasum -a 256 "${archive}" | awk '{print $1}')"
test "${actual_archive_sha256}" = "${expected_archive_sha256}" || {
    printf 'Wine source SHA-256 mismatch: %s\n' "${actual_archive_sha256}" >&2
    exit 1
}

for output in "${source_dir}" "${build_dir}"; do
    test ! -e "${output}" || {
        printf 'Refusing to replace existing output: %s\n' "${output}" >&2
        exit 1
    }
done

mkdir -p "${source_dir}" "${build_dir}"
tar -xJf "${archive}" --strip-components=1 -C "${source_dir}"
patch --batch --forward -d "${source_dir}" -p1 < "${patch_file}"

actual_patched_cpu_sha256="$(shasum -a 256 "${source_dir}/dlls/wow64cpu/cpu.c" | awk '{print $1}')"
test "${actual_patched_cpu_sha256}" = "${expected_patched_cpu_sha256}" || {
    printf 'Patched wow64cpu source SHA-256 mismatch: %s\n' "${actual_patched_cpu_sha256}" >&2
    exit 1
}

export PATH="/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/pkgconf/bin:/opt/homebrew/opt/mingw-w64/bin:${PATH}"
export CC="clang -arch x86_64"
export CXX="clang++ -arch x86_64"

cd "${build_dir}"
"${source_dir}/configure" \
    --build=x86_64-apple-darwin \
    --enable-archs=i386,x86_64 \
    --disable-tests \
    --with-x=no \
    --without-alsa \
    --without-coreaudio \
    --without-cups \
    --without-dbus \
    --without-ffmpeg \
    --without-fontconfig \
    --without-freetype \
    --without-gnutls \
    --without-gphoto \
    --without-gstreamer \
    --without-opencl \
    --without-opengl \
    --without-oss \
    --without-pcsclite \
    --without-pulse \
    --without-sane \
    --without-sdl \
    --without-usb \
    --without-v4l2 \
    --without-vulkan \
    --without-wayland
make -j"${AWILINE_WINE_BUILD_JOBS:-4}"

test -x "${build_dir}/wine"
printf 'Built Awiline runtime wine-11.0-rosetta at %s\n' "${build_dir}"
