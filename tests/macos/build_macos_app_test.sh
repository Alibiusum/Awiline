#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/../.." && pwd)"
app="${repo_root}/dist/Awiline.app"

"${repo_root}/scripts/build-macos-app.sh"

test -x "${app}/Contents/MacOS/Awiline"
test -x "${app}/Contents/Resources/awiline"
test -f "${app}/Contents/Info.plist"
test "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "${app}/Contents/Info.plist")" = "dev.awiline.pitch"
/usr/bin/codesign --verify --deep --strict "${app}"

printf 'build_macos_app_test: PASS\n'
