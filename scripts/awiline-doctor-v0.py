#!/usr/bin/env python3
"""Isolated, deterministic compatibility experiment runner (research v0)."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import time
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doctor.evidence import open_regular, bounded_text
from launcher.layout import Layout


# Capability descriptions, independent of programs and executable names.
CAPABILITY_DOMAINS = {
    "freetype": {"TEXT_FONT"},
    "fontconfig": {"TEXT_FONT"},
    "vulkan": {"GRAPHICS"},
    "wined3d": {"GRAPHICS"},
    "dxvk": {"GRAPHICS"},
    "coreaudio": {"AUDIO"},
    "mono": {"DOTNET"},
    "gecko": {"WEB"},
}


@dataclass
class CapabilityManifest:
    runtime_id: str
    wine_version: str
    wine_path: Path
    features: dict

    def serializable(self):
        return {**asdict(self), "wine_path": str(self.wine_path)}


@dataclass
class RunRecord:
    executable: str
    runtime_id: str
    exit_code: object
    signal: object
    duration_seconds: float
    crash_artifacts: list
    timed_out: bool
    wine_log: str = ""
    prefix: str = ""
    window_visible: object = None
    window_titles: object = None
    started_at: str = ""

    @property
    def failed(self):
        return bool(self.crash_artifacts) or self.signal is not None or (
            self.exit_code is not None and self.exit_code != 0
        )

    def serializable(self):
        return {**asdict(self), "failed": self.failed}


def capability_diff(baseline, candidate):
    return {
        name: [baseline.features.get(name), candidate.features.get(name)]
        for name in sorted(set(baseline.features) | set(candidate.features))
        if baseline.features.get(name) != candidate.features.get(name)
    }


def classify_subsystem(module, symbol=""):
    module = module.lower().removesuffix(".dll")
    symbol = symbol.lower()
    if module in {"gdi32", "usp10", "dwrite", "freetype"} or symbol.startswith("scriptstring"):
        return "TEXT_FONT"
    if module in {"d3d9", "d3d11", "d3d12", "dxgi", "wined3d", "opengl32", "ddraw"}:
        return "GRAPHICS"
    if module in {"mscoree", "clr"}:
        return "DOTNET"
    if module.startswith(("vcruntime", "msvcp")):
        return "MSVC_RUNTIME"
    if module in {"xaudio2_7", "xaudio2_9", "dsound", "mmdevapi"}:
        return "AUDIO"
    if module in {"wow64cpu", "ntdll"}:
        return "ARCH_EXECUTION"
    return "UNKNOWN"


def rank_candidates(baseline, alternatives, subsystem):
    ranked = []
    for candidate in alternatives:
        if candidate.runtime_id == baseline.runtime_id or candidate.wine_version != baseline.wine_version:
            continue
        differences = capability_diff(baseline, candidate)
        relevant = [
            name for name, (before, after) in differences.items()
            if before is False and after is True and subsystem in CAPABILITY_DOMAINS.get(name, set())
        ]
        if not relevant:
            continue
        ranked.append({
            "runtime_id": candidate.runtime_id,
            "wine_path": str(candidate.wine_path),
            "difference": differences,
            "reason": f"{subsystem}: enables {', '.join(relevant)}; {len(differences)} capability difference(s); same {baseline.wine_version}",
            "relevant_capabilities": relevant,
        })
    return sorted(ranked, key=lambda item: (len(item["difference"]), -len(item["relevant_capabilities"]), item["runtime_id"]))


def _feature_from_config(config, name):
    if f"--without-{name}" in config:
        return False
    if f"--with-{name}" in config or f"ac_cv_lib_soname_{name}=" in config or f"SONAME_LIB{name.upper()} " in config:
        return True
    return None


def read_manifest(build_directory, probe_prefix):
    build_directory = Path(build_directory).resolve()
    layout = Layout()
    if layout.packaged:
        if build_directory != layout.runtime_root.resolve(): raise ValueError('Unexpected standalone runtime')
        from launcher.setup import load_manifest
        manifest = load_manifest(layout)
        caps = manifest['capabilities']
        features = {name: True for name in ('coreaudio','vulkan','wow64','x86','x64','rosetta')}
        features.update(freetype=None,fontconfig=None,wined3d=True,dxvk=None,d3dmetal=None,mono=None,gecko=None)
        return CapabilityManifest(manifest['runtime_id'], 'wine-11.0', build_directory/'wine', features)
    wine = build_directory / "wine"
    config_file = build_directory / "config.log"
    if not wine.is_file() or not config_file.is_file():
        raise ValueError(f"runtime has no Wine executable/config.log: {build_directory}")
    config = config_file.read_text(errors="replace")
    query_env = {**os.environ, "WINEPREFIX": str(probe_prefix)}
    version = subprocess.run([str(wine), "--version"], env=query_env, text=True, capture_output=True, timeout=15, check=True).stdout.strip()
    features = {name: _feature_from_config(config, name) for name in ("freetype", "fontconfig", "vulkan", "coreaudio")}
    flags = re.search(r"--enable-archs=([^\s]+)", config)
    architectures = flags.group(1).split(",") if flags else []
    features.update({"x86": "i386" in architectures, "x64": "x86_64" in architectures,
                     "wow64": {"i386", "x86_64"}.issubset(architectures)})
    features["wined3d"] = (build_directory / "dlls/wined3d/i386-windows/wined3d.dll").is_file()
    features["dxvk"] = True if (build_directory / "lib/d9vk/d3d9.dll").is_file() else None
    features["d3dmetal"] = None
    features["mono"] = None
    features["gecko"] = None
    file_result = subprocess.run(["/usr/bin/file", str(wine)], text=True, capture_output=True, check=True).stdout
    features["rosetta"] = platform.machine() == "arm64" and "x86_64" in file_result
    return CapabilityManifest(build_directory.name, version, wine, features)


ARTIFACT_NAME = re.compile(r"crash|exception|\.dmp$|\.mdmp$|\.wer$|\.log$", re.I)
FATAL_TEXT = re.compile(r"Win32 Exception\s*:\s*Access violation|Unhandled exception|Unhandled page fault|fatal exception|segmentation fault", re.I)
UNHANDLED_WINE_TEXT = re.compile(r"Unhandled exception|Unhandled page fault|fatal exception|segmentation fault", re.I)


def artifact_snapshot(roots):
    snapshot = {}
    for root in roots:
        if not root.exists():
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
            for name in files:
                path = Path(directory) / name
                if path.is_symlink() or not ARTIFACT_NAME.search(name):
                    continue
                try:
                    stat = path.stat()
                    if stat.st_size > 64 * 1024 * 1024:
                        continue
                    with open_regular(path) as stream:
                        digest = hashlib.sha256(stream.read(2_000_000)).hexdigest()
                    snapshot[path] = (stat.st_mtime_ns, stat.st_size, digest)
                except OSError:
                    continue
    return snapshot


def external_target_roots(prefix):
    prefix = prefix.resolve()
    roots = set()
    for directory, dirs, files in os.walk(prefix, followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            if not path.is_symlink() or not os.path.isabs(os.readlink(path)):
                continue
            target = Path(os.readlink(path))
            if target != Path("/") and target != prefix and prefix not in target.parents:
                roots.add(target)
    return sorted(roots)


def changed_artifacts(before, after):
    return sorted(path for path, stamp in after.items() if before.get(path) != stamp)


def _preferred_pe_base(binary):
    tool = shutil.which("i686-w64-mingw32-objdump")
    if not tool:
        return 0x10000000
    result = subprocess.run([tool, "-p", str(binary)], capture_output=True, text=True, timeout=10)
    match = re.search(r"^ImageBase\s+([0-9A-Fa-f]+)", result.stdout, re.M)
    return int(match.group(1), 16) if match else 0x10000000


def symbolize(module, runtime_address, mapped_base, build_directory):
    stem = module.lower().removesuffix(".dll")
    binary = Path(build_directory) / "dlls" / stem / "i386-windows" / f"{stem}.dll"
    tool = shutil.which("i686-w64-mingw32-addr2line")
    if not binary.is_file() or not tool:
        return ""
    preferred_address = _preferred_pe_base(binary) + runtime_address - mapped_base
    result = subprocess.run([tool, "-f", "-C", "-e", str(binary), hex(preferred_address)],
                            capture_output=True, text=True, timeout=10)
    symbol = result.stdout.splitlines()[0].split("@")[0] if result.stdout else ""
    return "" if symbol in {"", "??"} else symbol


def parse_crash_artifact(path, build_directory, *, text=None):
    if text is None:
        from doctor.evidence import bounded_text
        text = bounded_text(path)
    exception = "access_violation" if re.search(r"access violation|page fault", text, re.I) else "fatal_exception"
    address_match = re.search(r"(?:Occured at address|at address)\s+0x([0-9A-Fa-f]+)", text, re.I)
    address = int(address_match.group(1), 16) if address_match else None
    module = "unknown"
    base = None
    if address is not None:
        for start, end, name in re.findall(r"(?m)^([0-9A-Fa-f]+)-([0-9A-Fa-f]+):\s+([^\r\n]+)", text):
            if int(start, 16) <= address < int(end, 16):
                module, base = Path(name.strip()).name.lower(), int(start, 16)
                break
    symbol = symbolize(module, address, base, build_directory) if base is not None else ""
    normalized_address = f"+0x{address - base:x}" if base is not None else (hex(address) if address is not None else "unknown")
    signature = f"{module}!{symbol or normalized_address}:{exception}"
    return {"path": str(path), "exception": exception, "module": module,
            "address": hex(address) if address is not None else None, "symbol": symbol,
            "signature": signature, "subsystem": classify_subsystem(module, symbol)}


def _clone_tree(source, destination):
    subprocess.run(["/bin/cp", "-cR", str(source), str(destination)], check=True, timeout=300)


def clone_isolated_prefix(source_prefix, destination):
    source_prefix = source_prefix.resolve(strict=True)
    if not source_prefix.is_dir() or destination.exists():
        raise ValueError("source prefix must exist and destination must be new")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _clone_tree(source_prefix, destination)
    external_root = destination.parent / "external"
    external_root.mkdir()
    count = 0
    for directory, dirs, files in os.walk(destination, followlinks=False):
        for name in dirs + files:
            link = Path(directory) / name
            if not link.is_symlink():
                continue
            target_text = os.readlink(link)
            if not os.path.isabs(target_text):
                continue
            target = Path(target_text)
            if target == Path("/"):
                link.unlink()  # Remove Wine's Z: mapping to the real host filesystem.
                continue
            if target == source_prefix or source_prefix in target.parents:
                replacement = destination / target.relative_to(source_prefix)
            else:
                count += 1
                replacement = external_root / str(count)
                if target.is_dir():
                    _clone_tree(target, replacement)
                elif target.is_file():
                    _clone_tree(target, replacement)
                else:
                    replacement.mkdir()
            link.unlink()
            link.symlink_to(replacement, target_is_directory=replacement.is_dir())
    return destination


def probe_windows(pid):
    """Best-effort macOS observation; unavailable is distinct from no window."""
    code = (
        "import CoreGraphics; import Foundation; "
        f"let pid = Int32({int(pid)}); "
        "let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String:Any]] ?? []; "
        "let mine = all.filter { ($0[kCGWindowOwnerPID as String] as? Int32) == pid }; "
        "let names = mine.compactMap { $0[kCGWindowName as String] as? String }; "
        "let visible = mine.contains { item in "
        "let b = item[kCGWindowBounds as String] as? [String:Any] ?? [:]; "
        "let w = b[\"Width\"] as? Int ?? 0; let h = b[\"Height\"] as? Int ?? 0; "
        "return w > 100 && h > 100 }; "
        "let data = try! JSONSerialization.data(withJSONObject:[\"observed\":(!mine.isEmpty),\"visible\":visible,\"titles\":names]); "
        "print(String(data:data,encoding:.utf8)!)"
    )
    try:
        layout = Layout()
        command = [str(layout.contents/"Helpers/doctor-window-probe"),str(int(pid))] if layout.packaged else ["/usr/bin/swift","-e",code]
        result = subprocess.run(command, capture_output=True,
                                text=True, timeout=12, check=True)
        observation = json.loads(result.stdout.strip().splitlines()[-1])
        return observation if observation.get("observed") else None
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def run_in_clone(manifest, source_prefix, source_executable, output, timeout_seconds):
    sandbox = output.resolve()
    sandbox.mkdir(parents=True, exist_ok=False)
    prefix = clone_isolated_prefix(source_prefix, sandbox / "prefix")
    executable = prefix / source_executable.resolve().relative_to(source_prefix.resolve())
    if not executable.is_file():
        raise ValueError("executable is not inside cloned source prefix")
    for name in ("home", "temp"):
        (sandbox / name).mkdir()
    env = {**os.environ, "WINEPREFIX": str(prefix), "HOME": str(sandbox / "home"),
           "TMPDIR": str(sandbox / "temp"), "WINEDLLOVERRIDES": "mscoree,mshtml=", "WINEDEBUG": "+seh"}
    roots = [sandbox / "external", prefix / "drive_c/users", prefix / "drive_c/windows/temp"]
    before = artifact_snapshot(roots)
    start = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    timed_out = False
    window_observation = None
    log = sandbox / "wine.log"
    with log.open("wb") as stream:
        process = subprocess.Popen([str(manifest.wine_path), str(executable)], cwd=executable.parent,
                                   env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        deadline = start + timeout_seconds
        while process.poll() is None and time.monotonic() < deadline:
            try:
                process.wait(timeout=min(4, max(0.1, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                if window_observation is None:
                    window_observation = probe_windows(process.pid)
        if process.poll() is None:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            exit_code = None
        else:
            exit_code = process.returncode
    duration = round(time.monotonic() - start, 3)
    server = manifest.wine_path.parent / "server" / "wineserver"
    if server.is_file():
        subprocess.run([str(server), "-k"], env=env, capture_output=True, timeout=15, check=False)
    changed = changed_artifacts(before, artifact_snapshot(roots))
    crashes = []
    for path in changed:
        try:
            from doctor.evidence import bounded_text
            content = bounded_text(path)
            if FATAL_TEXT.search(content) or path.suffix.lower() in {".dmp", ".mdmp"}:
                crashes.append(parse_crash_artifact(path, manifest.wine_path.parent))
        except OSError:
            continue
    try:
        from doctor.evidence import bounded_text
        if UNHANDLED_WINE_TEXT.search(bounded_text(log)) and not crashes:
            crashes.append(parse_crash_artifact(log, manifest.wine_path.parent))
    except OSError:
        pass
    return RunRecord(executable.name, manifest.runtime_id, exit_code,
                     -exit_code if exit_code is not None and exit_code < 0 else None,
                     duration, crashes, timed_out, str(log), str(prefix),
                     window_observation["visible"] if window_observation else None,
                     window_observation["titles"] if window_observation else None,
                     started_at)


def compare_progress(baseline, candidate):
    old_signatures = {item["signature"] for item in baseline.crash_artifacts}
    new_signatures = {item["signature"] for item in candidate.crash_artifacts}
    if old_signatures & new_signatures:
        return "SAME_FAILURE"
    if candidate.failed and new_signatures:
        return "DIFFERENT_FAILURE"
    if candidate.failed and not baseline.failed:
        return "REGRESSED"
    if baseline.failed and not candidate.failed and candidate.duration_seconds >= baseline.duration_seconds + 5:
        return "PROGRESSED"
    return "SUCCESS_UNKNOWN"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-prefix", type=Path, required=True)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--baseline-build", type=Path, required=True)
    parser.add_argument("--catalog-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline-timeout", type=int, default=20)
    parser.add_argument("--retry-timeout", type=int, default=30)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("output directory must not already exist")
    if args.source_prefix.resolve() not in args.executable.resolve().parents:
        parser.error("executable must be inside source prefix")
    if args.source_prefix.resolve() in args.output.resolve().parents:
        parser.error("output must be outside source prefix")
    args.output.mkdir(parents=True)
    probe = args.output / "version-probe-prefix"
    baseline = read_manifest(args.baseline_build, probe)
    catalog = []
    for directory in sorted(args.catalog_root.iterdir()):
        if directory.is_dir() and (directory / "config.log").is_file() and (directory / "wine").is_file():
            try:
                catalog.append(read_manifest(directory, probe))
            except (OSError, subprocess.SubprocessError, ValueError):
                continue
    source_roots = [args.source_prefix] + external_target_roots(args.source_prefix)
    source_before = artifact_snapshot(source_roots)
    old = run_in_clone(baseline, args.source_prefix, args.executable, args.output / "baseline", args.baseline_timeout)
    failure = old.crash_artifacts[0] if old.crash_artifacts else {}
    subsystem = failure.get("subsystem", "UNKNOWN")
    ranked = rank_candidates(baseline, catalog, subsystem)
    candidate = next((item for item in catalog if ranked and item.runtime_id == ranked[0]["runtime_id"]), None)
    retry = run_in_clone(candidate, args.source_prefix, args.executable, args.output / "retry", args.retry_timeout) if candidate else None
    result = compare_progress(old, retry) if retry else "NO_RELEVANT_CANDIDATE"
    source_unchanged = source_before == artifact_snapshot(source_roots)
    program_file = args.executable.resolve()
    program = {"executable": str(program_file), "sha256": hashlib.sha256(program_file.read_bytes()).hexdigest(),
               "architecture": subprocess.run(["/usr/bin/file", "-b", str(program_file)],
                                               capture_output=True, text=True, check=True).stdout.strip()}
    report = {"schema_version": 1, "baseline": baseline.serializable(),
              "program": program, "host": {"architecture": platform.machine(), "macos_version": platform.mac_ver()[0]},
              "catalog": [item.serializable() for item in catalog], "baseline_run": old.serializable(),
              "classified_subsystem": subsystem, "ranked_candidates": ranked,
              "retry_run": retry.serializable() if retry else None, "progress": result,
              "source_artifacts_unchanged": source_unchanged,
              "interpretation": "PROGRESSED is an observed improvement, not verified gameplay or a permanent working profile."}
    report_path = args.output / "report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    if result == "PROGRESSED" and source_unchanged:
        (args.output / "better-configuration.json").write_text(json.dumps({
            "schema_version": 1, "source": str(report_path), "runtime_id": candidate.runtime_id,
            "wine_path": str(candidate.wine_path), "status": "progressed_unverified"
        }, indent=2) + "\n")
    print(json.dumps({"report": str(report_path), "baseline_failure": old.failed,
                      "subsystem": subsystem, "candidate": candidate.runtime_id if candidate else None,
                      "progress": result, "source_artifacts_unchanged": source_unchanged}))
    return 0 if source_unchanged else 1


if __name__ == "__main__":
    raise SystemExit(main())
