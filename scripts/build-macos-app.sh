#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
app="${repo_root}/dist/Awiline.app"
contents="${app}/Contents"
macos_dir="${contents}/MacOS"
resources_dir="${contents}/Resources"
cli="${repo_root}/.awiline-dev/build/awiline-mvp/awiline"

test -x "${cli}" || {
    printf 'Missing Awiline CLI: %s\n' "${cli}" >&2
    printf 'Build it with: cmake --build .awiline-dev/build/awiline-mvp\n' >&2
    exit 1
}

rm -rf "${app}"
mkdir -p "${macos_dir}" "${resources_dir}"

/usr/bin/swiftc \
    -swift-version 5 \
    -parse-as-library \
    -O \
    -framework AppKit \
    -framework SwiftUI \
    -framework UniformTypeIdentifiers \
    "${repo_root}/macos/AwilineModel.swift" \
    "${repo_root}/macos/AwilineCLI.swift" \
    "${repo_root}/macos/ContentView.swift" \
    "${repo_root}/macos/AwilineApp.swift" \
    -o "${macos_dir}/Awiline"

cp "${repo_root}/macos/Info.plist" "${contents}/Info.plist"
cp "${cli}" "${resources_dir}/awiline"
chmod 755 "${macos_dir}/Awiline" "${resources_dir}/awiline"

/usr/bin/codesign --force --deep --sign - "${app}" >/dev/null
/usr/bin/codesign --verify --deep --strict "${app}"

printf 'Built %s\n' "${app}"
