#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
source_file="${repo_root}/tests/windows/awiline_game_smoke.cpp"
output_dir="${repo_root}/.awiline-dev/build/windows-game-smoke"

mkdir -p "${output_dir}"

common_flags=(
    -std=c++20
    -O2
    -DNDEBUG
    -DWIN32_LEAN_AND_MEAN
    -DNOMINMAX
    -DUNICODE
    -D_UNICODE
    -Wall
    -Wextra
    -Wpedantic
    -static
    -static-libgcc
    -static-libstdc++
    -Wl,--no-insert-timestamp
)
link_libraries=(
    -ld3d9
    -lgdi32
    -luser32
)

i686-w64-mingw32-g++ \
    "${common_flags[@]}" \
    "${source_file}" \
    -o "${output_dir}/awiline_game_smoke-x86.exe" \
    "${link_libraries[@]}"

x86_64-w64-mingw32-g++ \
    "${common_flags[@]}" \
    "${source_file}" \
    -o "${output_dir}/awiline_game_smoke-x64.exe" \
    "${link_libraries[@]}"

file \
    "${output_dir}/awiline_game_smoke-x86.exe" \
    "${output_dir}/awiline_game_smoke-x64.exe"
shasum -a 256 \
    "${output_dir}/awiline_game_smoke-x86.exe" \
    "${output_dir}/awiline_game_smoke-x64.exe"
