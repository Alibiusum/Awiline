#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
if test "${1:-}" = "--standalone"; then
    shift
    exec /bin/bash "${script_dir}/build-standalone-app.sh" "$@"
fi
app="${repo_root}/dist/Awiline.app"
cli="${repo_root}/.awiline-dev/build/awiline-mvp/awiline"

app_is_running() {
    local executable="${app}/Contents/MacOS/Awiline"
    local pid process_path
    while read -r pid; do
        process_path="$(/bin/ps -p "${pid}" -o comm= 2>/dev/null)"
        if test "${process_path}" = "${executable}"; then
            return 0
        fi
    done < <(/usr/bin/pgrep -x Awiline)
    return 1
}

if app_is_running; then
    printf 'Awiline is running. Quit it before rebuilding the app.\n' >&2
    exit 1
fi

signing_identity="${AWILINE_SIGNING_IDENTITY:-}"
if test -z "${signing_identity}"; then
    printf 'Set AWILINE_SIGNING_IDENTITY to a persistent code signing identity.\n' >&2
    exit 1
fi

test -x "${cli}" || {
    printf 'Missing Awiline CLI: %s\n' "${cli}" >&2
    printf 'Build it with: cmake --build .awiline-dev/build/awiline-mvp\n' >&2
    exit 1
}

mkdir -p "${repo_root}/dist"
build_root="$(mktemp -d "${repo_root}/dist/.Awiline-build.XXXXXX")"
staged_app="${build_root}/Awiline.app"
previous_app="${build_root}/previous.app"
cleanup() {
    if test -d "${previous_app}" && ! test -e "${app}"; then
        mv "${previous_app}" "${app}"
    fi
    if test -d "${build_root}"; then
        /bin/rm -R -- "${build_root}"
    fi
}
trap cleanup EXIT
contents="${staged_app}/Contents"
macos_dir="${contents}/MacOS"
resources_dir="${contents}/Resources"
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
    "${repo_root}/macos/AwilineTheme.swift" \
    "${repo_root}/macos/LibraryViewModel.swift" \
    "${repo_root}/macos/GameDetailView.swift" \
    "${repo_root}/macos/EnvironmentsView.swift" \
    "${repo_root}/macos/ContentView.swift" \
    "${repo_root}/macos/AwilineApp.swift" \
    -o "${macos_dir}/Awiline"

cp "${repo_root}/macos/Info.plist" "${contents}/Info.plist"
/usr/libexec/PlistBuddy -c "Add :AwilineRepositoryRoot string ${repo_root}" "${contents}/Info.plist"
cp "${repo_root}/macos/Resources/Awiline.icns" "${resources_dir}/Awiline.icns"
cp "${repo_root}/macos/Resources/AwilineBrand.png" "${resources_dir}/AwilineBrand.png"
cp "${repo_root}/macos/Resources/AwilineHero.png" "${resources_dir}/AwilineHero.png"
cp "${cli}" "${resources_dir}/awiline"
cp "${repo_root}/launcher/builtin-profiles.json" "${resources_dir}/builtin-profiles.json"
chmod 755 "${macos_dir}/Awiline" "${resources_dir}/awiline"

/usr/bin/codesign --force --sign "${signing_identity}" "${resources_dir}/awiline" >/dev/null
/usr/bin/codesign --force --sign "${signing_identity}" "${staged_app}" >/dev/null
/usr/bin/codesign --verify --deep --strict "${staged_app}"

if app_is_running; then
    printf 'Awiline started during the build. Quit it before replacing the app.\n' >&2
    exit 1
fi
if test -e "${app}"; then
    mv "${app}" "${previous_app}"
fi
mv "${staged_app}" "${app}"

printf 'Built %s\n' "${app}"
