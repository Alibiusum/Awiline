#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
cli="${repo_root}/dist/Awiline.app/Contents/Resources/awiline"
wine="${repo_root}/.awiline-dev/build/wine-11.0-freetype/wine"
game="${repo_root}/.awiline-dev/state/bottles/trackmania-official/prefix/drive_c/Program Files (x86)/TmNationsForever/TmForever.exe"

fail() {
    printf '[FAIL] %s\n' "$1" >&2
    exit 1
}

test -x "${repo_root}/dist/Awiline.app/Contents/MacOS/Awiline" || fail 'Awiline app is missing'
test -x "${cli}" || fail 'Awiline CLI is missing from app'
test -x "${wine}" || fail 'TrackMania Wine runtime is missing'
test -f "${game}" || fail 'Official TrackMania executable is missing'
printf '[PASS] Awiline app, CLI, runtime and game files\n'

test "$("${wine}" --version)" = 'wine-11.0' || fail 'TrackMania Wine version changed'
test "$(shasum -a 256 "${wine}" | cut -d ' ' -f 1)" = \
    'b75003c284dc9ac5582762c05def6ec2b5fd4f85a295fd388940f219a5ae5e80' \
    || fail 'TrackMania Wine build changed'
test "$(shasum -a 256 "${game}" | cut -d ' ' -f 1)" = \
    '3847cf9f20bfc63914450060ed528c12104f743d96ad23d6e76abd178de8c84f' \
    || fail 'TrackMania executable changed'
printf '[PASS] Verified working Wine and game binaries\n'

doctor_output="$("${cli}" doctor 2>&1)" || fail 'Awiline doctor failed'
grep -Fq 'Wine executable launch: PASS' <<<"${doctor_output}" || fail 'Wine launch check failed'
grep -Fq 'Rosetta: PASS' <<<"${doctor_output}" || fail 'Rosetta check failed'
printf '[PASS] Awiline doctor and Rosetta\n'

bottle_output="$("${cli}" bottle inspect trackmania-official 2>&1)" \
    || fail 'TrackMania bottle is unavailable'
grep -Fq 'runtime_id: wine-11.0-freetype' <<<"${bottle_output}" \
    || fail 'TrackMania bottle points to a different runtime'
grep -Fq 'state: ready' <<<"${bottle_output}" || fail 'TrackMania bottle is not ready'
printf '[PASS] TrackMania bottle uses isolated working runtime\n'

printf '\nTRACKMANIA DEMO READY\n'
