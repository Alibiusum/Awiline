#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"

cli="${AWILINE_CLI_PATH:-${repo_root}/.awiline-dev/build/awiline-mvp/awiline}"
demo_exe="${AWILINE_DEMO_EXE_PATH:-${repo_root}/.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x86.exe}"
bottle_id="${AWILINE_BOTTLE_ID:-runtime-promotion-smoke}"

fail() {
    printf '[FAIL] %s\n' "$1" >&2
    exit 1
}

test -x "${cli}" || fail "Awiline CLI is missing or not executable: ${cli}"
printf '[PASS] Awiline CLI\n'

if ! doctor_output="$("${cli}" doctor 2>&1)"; then
    fail "awiline doctor did not pass"
fi
grep -Fq 'Runtime: wine-11.0-rosetta [PASS]' <<<"${doctor_output}" \
    || fail "production runtime is unavailable"
grep -Fq 'Wine executable launch: PASS' <<<"${doctor_output}" \
    || fail "Wine runtime did not launch"
grep -Fq 'Rosetta: PASS' <<<"${doctor_output}" \
    || fail "Rosetta was not confirmed"
printf '[PASS] doctor\n'
printf '[PASS] Rosetta\n'
printf '[PASS] wine-11.0-rosetta runtime\n'

if ! bottle_output="$("${cli}" bottle inspect "${bottle_id}" 2>&1)"; then
    fail "demo bottle is unavailable: ${bottle_id}"
fi
grep -Fq 'runtime_id: wine-11.0-rosetta' <<<"${bottle_output}" \
    || fail "demo bottle does not use wine-11.0-rosetta"
grep -Fq 'state: ready' <<<"${bottle_output}" \
    || fail "demo bottle is not Ready"
printf '[PASS] %s bottle Ready\n' "${bottle_id}"

test -f "${demo_exe}" || fail "demo EXE is missing: ${demo_exe}"
case "${demo_exe}" in
    *.[eE][xX][eE]) ;;
    *) fail "demo target is not an .exe file" ;;
esac
printf '[PASS] x86 D3D9 demo EXE\n'

printf '\nAWILINE DEMO READY\n'
