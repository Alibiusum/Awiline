#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"

wine="${repo_root}/.awiline-dev/build/wine-11.0-minimal/wine"
prefix="${repo_root}/.awiline-dev/prefixes/pe-smoke-noaddons"
x64_exe="${repo_root}/.awiline-dev/build/pe-smoke/hello-x64.exe"
x86_exe="${repo_root}/.awiline-dev/build/pe-smoke/hello-x86.exe"

test -x "${wine}"
test -f "${x64_exe}"
test -f "${x86_exe}"

export WINEPREFIX="${prefix}"
export WINEARCH=wow64
# A2 bootstrap workaround: prevent the Mono/HTML add-on bootstrap from
# blocking Wineboot before it reaches the i386 Wow64Install pass.
export WINEDLLOVERRIDES="mscoree,mshtml="

printf 'Awiline A2 PE smoke (diagnostic no-addons prefix): X64\n'
"${wine}" "${x64_exe}"

printf 'Awiline A2 PE smoke (diagnostic no-addons prefix): X86\n'
"${wine}" "${x86_exe}"

printf 'PASS: both Awiline PE smoke executables exited successfully.\n'
