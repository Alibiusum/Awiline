#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/../.." && pwd)"
fixture_dir="$(mktemp -d /tmp/awiline-preflight-test.XXXXXX)"
trap 'rm -rf "${fixture_dir}"' EXIT

fake_cli="${fixture_dir}/awiline"
demo_exe="${fixture_dir}/demo.exe"

printf '%s\n' \
    '#!/usr/bin/env bash' \
    'set -euo pipefail' \
    'if [[ "$1" == "doctor" ]]; then' \
    '  printf "%s\\n" "Runtime: wine-11.0-rosetta [PASS]" "Wine executable launch: PASS" "Rosetta: PASS (x86_64 Wine launched on arm64)"' \
    'elif [[ "$1 $2" == "bottle inspect" ]]; then' \
    '  printf "runtime_id: wine-11.0-rosetta\\n"' \
    '  printf "state: %s\\n" "${FAKE_BOTTLE_STATE:-ready}"' \
    'else' \
    '  exit 64' \
    'fi' >"${fake_cli}"
chmod +x "${fake_cli}"
printf 'MZ' >"${demo_exe}"

ready_output="$({
    AWILINE_CLI_PATH="${fake_cli}" \
    AWILINE_DEMO_EXE_PATH="${demo_exe}" \
    "${repo_root}/scripts/demo-preflight.sh"
})"
grep -Fq 'AWILINE DEMO READY' <<<"${ready_output}"

if FAKE_BOTTLE_STATE=broken \
    AWILINE_CLI_PATH="${fake_cli}" \
    AWILINE_DEMO_EXE_PATH="${demo_exe}" \
    "${repo_root}/scripts/demo-preflight.sh" >/dev/null 2>&1; then
    printf 'preflight unexpectedly accepted a broken bottle\n' >&2
    exit 1
fi

if AWILINE_CLI_PATH="${fake_cli}" \
    AWILINE_DEMO_EXE_PATH="${fixture_dir}/missing.exe" \
    "${repo_root}/scripts/demo-preflight.sh" >/dev/null 2>&1; then
    printf 'preflight unexpectedly accepted a missing demo executable\n' >&2
    exit 1
fi

printf 'demo_preflight_test: PASS\n'
