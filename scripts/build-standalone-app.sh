#!/usr/bin/env bash
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
build="${repo_root}/.awiline-dev/build/standalone-app"
dependencies="${AWILINE_STANDALONE_DEPENDENCIES:-${repo_root}/.awiline-dev/standalone/dependencies/Contents}"
test -d "${dependencies}/Frameworks/Wine" || { printf 'Missing prepared, receipted standalone dependencies: %s\n' "$dependencies" >&2; exit 1; }
cmake -S "$repo_root" -B "$build" -DCMAKE_BUILD_TYPE=Release -DAWILINE_STANDALONE=ON
cmake --build "$build" --parallel 4
mkdir -p "${build}/app-helpers"
/usr/bin/swiftc -swift-version 5 -target arm64-apple-macos26.0 -parse-as-library -O \
    -framework AppKit -framework SwiftUI -framework UniformTypeIdentifiers \
    "$repo_root"/macos/*.swift -o "${build}/app-helpers/Awiline"
/usr/bin/swiftc -swift-version 5 -target arm64-apple-macos26.0 -O \
    "$repo_root/scripts/doctor-window-probe.swift" -o "${build}/app-helpers/doctor-window-probe"
/usr/bin/swiftc -swift-version 5 -target arm64-apple-macos26.0 -parse-as-library -O \
    "$repo_root/scripts/doctor-capture-window.swift" -o "${build}/app-helpers/doctor-capture-window"
/usr/bin/clang -target x86_64-apple-macos26.0 -O2 "$repo_root/scripts/rosetta-check.c" -o "${build}/app-helpers/RosettaCheck"
mingw_cc="${AWILINE_MINGW_CC:-x86_64-w64-mingw32-gcc}"
"${mingw_cc}" -Wall -Wextra -Werror -O2 -municode \
    "$repo_root/launcher/windows/steam_webhelper.c" -lshell32 -luser32 \
    -o "${build}/app-helpers/steamwebhelper-wrapper.exe"
"${mingw_cc}" -Wall -Wextra -Werror -O2 -shared \
    "$repo_root/launcher/windows/steam_quit_hook.c" -luser32 \
    -o "${build}/app-helpers/awiline-steam-quit-hook.dll"
wrapper_compiler_version="$("${mingw_cc}" -dumpfullversion)"
wrapper_compiler_target="$("${mingw_cc}" -dumpmachine)"
exec /usr/bin/python3 "$script_dir/standalone_bundle.py" \
    --dependencies "$dependencies" --app "$repo_root/dist/standalone/Awiline.app" \
    --native-helper "$build/awiline" --gui "${build}/app-helpers/Awiline" \
    --window-probe "${build}/app-helpers/doctor-window-probe" \
    --capture-helper "${build}/app-helpers/doctor-capture-window" \
    --rosetta-executable "${build}/app-helpers/RosettaCheck" \
    --steam-wrapper "${build}/app-helpers/steamwebhelper-wrapper.exe" \
    --steam-wrapper-compiler-version "${wrapper_compiler_version}" \
    --steam-wrapper-target "${wrapper_compiler_target}" "$@"
