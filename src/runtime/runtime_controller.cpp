#include "runtime/runtime_controller.h"

#include <CommonCrypto/CommonDigest.h>
#include <algorithm>
#include <array>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <string_view>
#include <system_error>
#include <utility>

namespace awiline::runtime {
namespace {

constexpr std::array<std::string_view, 8> kControlledParentVariables{
    "HOME",
    "USER",
    "LOGNAME",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "LC_MESSAGES",
};

constexpr std::array<std::string_view, 4> kWinePolicyVariables{
    "WINEPREFIX",
    "WINEARCH",
    "WINEDLLOVERRIDES",
    "WINEDEBUG",
};
constexpr std::string_view kDyldInjectionVariable = "DYLD_LIBRARY_PATH";

core::Status InvalidPath(std::string message)
{
    return core::Status{core::ErrorCode::InvalidArgument, std::move(message)};
}

core::Status NotReady(std::string message)
{
    return core::Status{core::ErrorCode::BottleNotReady, std::move(message)};
}

core::Status ValidatePrefixForLaunch(const std::filesystem::path& prefix)
{
    if (prefix.empty() || !prefix.is_absolute()) {
        return InvalidPath("Wine prefix must be an absolute path");
    }
    if (prefix.native().find('\0') != std::string::npos) {
        return InvalidPath("Wine prefix must not contain NUL");
    }

    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(prefix, error);
    if (error || std::filesystem::is_symlink(status)
        || !std::filesystem::is_directory(status)) {
        std::string message = "Wine prefix must be an existing real directory: '" + prefix.string() + "'";
        if (error) {
            message += ": " + error.message();
        }
        return InvalidPath(std::move(message));
    }
    return core::Status::Ok();
}

core::Status ValidateRuntimeGuestSupport(const RuntimeDescriptor& descriptor)
{
    if (!descriptor.guestX64Supported || !descriptor.guestX86Supported) {
        return core::Status{
            core::ErrorCode::RuntimeVersionMismatch,
            "runtime does not provide both x64 and x86 Wow64 guest support",
        };
    }
    if (descriptor.wineExecutable.empty() || !descriptor.wineExecutable.is_absolute()) {
        return core::Status{
            core::ErrorCode::RuntimeUnavailable,
            "runtime Wine executable path is not absolute",
        };
    }
    return core::Status::Ok();
}

core::Status ValidateHealthDirectory(
    const std::filesystem::path& path,
    std::string_view description)
{
    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(path, error);
    if (error || std::filesystem::is_symlink(status)
        || !std::filesystem::is_directory(status)) {
        std::string message = std::string{description} + " is missing or invalid: '" + path.string() + "'";
        if (error) {
            message += ": " + error.message();
        }
        return NotReady(std::move(message));
    }
    return core::Status::Ok();
}

core::Status ValidateCorePeFile(const std::filesystem::path& path)
{
    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(path, error);
    if (error || std::filesystem::is_symlink(status)
        || !std::filesystem::is_regular_file(status)) {
        return NotReady("core Wine PE file is missing or invalid: '" + path.string() + "'");
    }
    const std::uintmax_t size = std::filesystem::file_size(path, error);
    if (error || size < 2) {
        return NotReady("core Wine PE file is empty or unreadable: '" + path.string() + "'");
    }

    std::ifstream input(path, std::ios::binary);
    char signature[2]{};
    input.read(signature, 2);
    if (!input || signature[0] != 'M' || signature[1] != 'Z') {
        return NotReady("core Wine file does not have a PE signature: '" + path.string() + "'");
    }
    return core::Status::Ok();
}

core::Status ValidateWindowsExecutable(const std::filesystem::path& executable)
{
    if (executable.empty() || !executable.is_absolute()) {
        return InvalidPath("Windows executable must be an absolute path");
    }
    if (executable.native().find('\0') != std::string::npos) {
        return InvalidPath("Windows executable must not contain NUL");
    }
    std::error_code error;
    if (!std::filesystem::is_regular_file(executable, error)) {
        std::string message =
            "Windows executable must be an existing regular file: '" + executable.string() + "'";
        if (error) {
            message += ": " + error.message();
        }
        return InvalidPath(std::move(message));
    }
    return core::Status::Ok();
}

core::StatusOr<std::string> Sha256File(const std::filesystem::path& path)
{
    std::ifstream input(path, std::ios::binary);
    if (!input) {
        return NotReady("graphics provider library cannot be read: '" + path.string() + "'");
    }
    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    std::array<char, 1024 * 1024> buffer{};
    while (input) {
        input.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
        const std::streamsize count = input.gcount();
        if (count > 0) {
            CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(count));
        }
    }
    if (!input.eof()) {
        return NotReady("graphics provider library read failed: '" + path.string() + "'");
    }
    std::array<unsigned char, CC_SHA256_DIGEST_LENGTH> digest{};
    CC_SHA256_Final(digest.data(), &context);
    std::ostringstream text;
    text << std::hex << std::setfill('0');
    for (const unsigned char byte : digest) {
        text << std::setw(2) << static_cast<unsigned int>(byte);
    }
    return text.str();
}

core::Status ApplyBottleGraphicsSupport(
    const std::filesystem::path& prefix,
    std::string_view runtime_id,
    core::Environment& environment)
{
    const std::filesystem::path support = prefix.parent_path() / "awiline-support";
    std::error_code error;
    const auto support_status = std::filesystem::symlink_status(support, error);
    if (error == std::errc::no_such_file_or_directory) {
        return core::Status::Ok();
    }
    if (error || std::filesystem::is_symlink(support_status)
        || !std::filesystem::is_directory(support_status)) {
        return NotReady("bottle support directory is invalid: '" + support.string() + "'");
    }
    const std::filesystem::path graphics = support / "graphics";
    error.clear();
    const auto graphics_status = std::filesystem::symlink_status(graphics, error);
    if (error == std::errc::no_such_file_or_directory) {
        return core::Status::Ok();
    }
    if (error || std::filesystem::is_symlink(graphics_status)
        || !std::filesystem::is_directory(graphics_status)) {
        return NotReady("bottle graphics support directory is invalid: '" + graphics.string() + "'");
    }

    const std::filesystem::path config = graphics / "runtime.conf";
    const std::filesystem::path provider = graphics / "provider.json";
    const std::filesystem::path library_directory = graphics / "moltenvk";
    const std::filesystem::path library = library_directory / "libMoltenVK.dylib";
    for (const auto& item : {std::pair{config, "graphics runtime configuration"},
                             std::pair{provider, "graphics provider metadata"},
                             std::pair{library_directory, "MoltenVK directory"},
                             std::pair{library, "MoltenVK library"}}) {
        error.clear();
        const auto status = std::filesystem::symlink_status(item.first, error);
        const bool directory = item.first == library_directory;
        if (error || std::filesystem::is_symlink(status)
            || (directory ? !std::filesystem::is_directory(status) : !std::filesystem::is_regular_file(status))) {
            return NotReady(std::string{item.second} + " is missing or invalid: '" + item.first.string() + "'");
        }
    }

    std::ifstream input(config, std::ios::binary);
    std::string schema, overrides, expected_hash, extra;
    if (!std::getline(input, schema) || !std::getline(input, overrides)
        || !std::getline(input, expected_hash) || std::getline(input, extra)
        || schema != "schema_version=1"
        || overrides != "dll_overrides=d3d11=n;d3d10core=n"
        || !std::string_view{expected_hash}.starts_with("moltenvk_sha256=")
        || expected_hash.size() != std::string_view{"moltenvk_sha256="}.size() + 64) {
        return NotReady("bottle graphics runtime configuration is malformed");
    }
    const std::string expected = expected_hash.substr(std::string{"moltenvk_sha256="}.size());
    if (!std::all_of(expected.begin(), expected.end(), [](unsigned char c) {
            return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
        })) {
        return NotReady("bottle graphics runtime hash is malformed");
    }
    const auto actual = Sha256File(library);
    if (!actual.ok() || actual.value() != expected) {
        return NotReady("bottle MoltenVK library failed SHA-256 verification");
    }

    const std::string prior = environment.Get("WINEDLLOVERRIDES").value_or(
        runtime_id == "wine-11.0-freetype" ? "mscoree,mshtml=" : "");
    environment.Set("WINEDLLOVERRIDES", prior.empty() ? "d3d11=n;d3d10core=n"
                                                        : prior + ";d3d11=n;d3d10core=n");
    environment.Set("DYLD_LIBRARY_PATH", library_directory.string());
    return core::Status::Ok();
}

}  // namespace

core::Environment BuildControlledHostEnvironment()
{
    core::Environment environment;
    environment.Set("PATH", "/usr/bin:/bin:/usr/sbin:/sbin");
    for (const std::string_view key : kControlledParentVariables) {
        const std::string key_string{key};
        if (const char* value = std::getenv(key_string.c_str())) {
            environment.Set(key_string, value);
        }
    }
    for (const std::string_view key : kWinePolicyVariables) {
        environment.Remove(key);
    }
    environment.Remove(kDyldInjectionVariable);
    return environment;
}

RuntimeController::RuntimeController(
    const RuntimeCatalog& catalog,
    process::IProcessRunner& process_runner,
    core::Environment base_environment)
    : catalog_(catalog)
    , process_runner_(process_runner)
    , base_environment_(std::move(base_environment))
{
    for (const std::string_view key : kWinePolicyVariables) {
        base_environment_.Remove(key);
    }
    base_environment_.Remove(kDyldInjectionVariable);
}

core::Environment RuntimeController::WineEnvironment(
    const std::filesystem::path& prefix,
    bool bootstrap,
    bottle::BootstrapAddonPolicy policy) const
{
    core::Environment environment = base_environment_;
    for (const std::string_view key : kWinePolicyVariables) {
        environment.Remove(key);
    }
    environment.Remove(kDyldInjectionVariable);
    environment.Set("WINEPREFIX", prefix.string());
    if (bootstrap) {
        environment.Set("WINEARCH", "wow64");
        if (policy == bottle::BootstrapAddonPolicy::DisabledDuringBootstrap) {
            environment.Set("WINEDLLOVERRIDES", "mscoree,mshtml=");
        }
    }
    return environment;
}

core::Status RuntimeController::Bootstrap(
    const bottle::BottleMetadata& metadata,
    const std::filesystem::path& prefix)
{
    const auto descriptor = catalog_.Find(metadata.runtimeId);
    if (!descriptor.ok()) {
        return descriptor.status();
    }
    const core::Status runtime_status = ValidateRuntimeGuestSupport(descriptor.value());
    if (!runtime_status.ok()) {
        return runtime_status;
    }
    const core::Status prefix_status = ValidatePrefixForLaunch(prefix);
    if (!prefix_status.ok()) {
        return prefix_status;
    }

    const auto result = process_runner_.Run(process::ProcessSpec{
        descriptor.value().wineExecutable,
        {"wineboot", "--init"},
        WineEnvironment(prefix, true, metadata.bootstrapAddonPolicy),
        std::nullopt,
    });
    if (!result.ok()) {
        return result.status();
    }
    if (result.value().termination != process::ProcessTerminationKind::Exited
        || result.value().exitCode != 0) {
        return core::Status{
            core::ErrorCode::BottleBootstrapFailed,
            "Wineboot did not exit successfully",
        };
    }
    return core::Status::Ok();
}

core::Status RuntimeController::CheckHealth(
    const bottle::BottleMetadata& metadata,
    const std::filesystem::path& prefix) const
{
    const auto descriptor = catalog_.Find(metadata.runtimeId);
    if (!descriptor.ok()) {
        return descriptor.status();
    }
    const core::Status runtime_status = ValidateRuntimeGuestSupport(descriptor.value());
    if (!runtime_status.ok()) {
        return runtime_status;
    }
    if (prefix.empty() || !prefix.is_absolute() || prefix.native().find('\0') != std::string::npos) {
        return NotReady("Wine prefix health path is not a valid absolute path");
    }

    const core::Status prefix_status = ValidateHealthDirectory(prefix, "Wine prefix");
    if (!prefix_status.ok()) {
        return prefix_status;
    }
    const std::filesystem::path system32 = prefix / "drive_c/windows/system32";
    const std::filesystem::path syswow64 = prefix / "drive_c/windows/syswow64";
    const core::Status system32_status = ValidateHealthDirectory(system32, "Wine system32");
    if (!system32_status.ok()) {
        return system32_status;
    }
    const core::Status syswow64_status = ValidateHealthDirectory(syswow64, "Wine SysWOW64");
    if (!syswow64_status.ok()) {
        return syswow64_status;
    }

    for (const std::string_view name : {"ntdll.dll", "kernel32.dll", "kernelbase.dll"}) {
        const core::Status native_status = ValidateCorePeFile(system32 / name);
        if (!native_status.ok()) {
            return native_status;
        }
        const core::Status wow64_status = ValidateCorePeFile(syswow64 / name);
        if (!wow64_status.ok()) {
            return wow64_status;
        }
    }

    std::error_code error;
    std::filesystem::directory_iterator iterator{syswow64, error};
    if (error || iterator == std::filesystem::directory_iterator{}) {
        return NotReady("Wine SysWOW64 directory is empty or unreadable");
    }
    return core::Status::Ok();
}

core::StatusOr<process::ProcessResult> RuntimeController::ProbeRuntime(
    const bottle::RuntimeId& runtime_id,
    const std::filesystem::path& explicit_prefix)
{
    const auto descriptor = catalog_.Find(runtime_id);
    if (!descriptor.ok()) {
        return descriptor.status();
    }
    const core::Status runtime_status = ValidateRuntimeGuestSupport(descriptor.value());
    if (!runtime_status.ok()) {
        return runtime_status;
    }
    if (explicit_prefix.empty() || !explicit_prefix.is_absolute()
        || explicit_prefix.native().find('\0') != std::string::npos) {
        return InvalidPath("runtime probe WINEPREFIX must be a valid absolute path");
    }
    std::error_code error;
    const std::filesystem::file_status prefix_status =
        std::filesystem::symlink_status(explicit_prefix, error);
    if (!error && std::filesystem::exists(prefix_status)) {
        return InvalidPath("runtime probe WINEPREFIX must not already exist");
    }
    if (error && error != std::errc::no_such_file_or_directory) {
        return InvalidPath("failed to inspect runtime probe WINEPREFIX: " + error.message());
    }

    return process_runner_.Run(process::ProcessSpec{
        descriptor.value().wineExecutable,
        {"--version"},
        WineEnvironment(
            explicit_prefix,
            false,
            bottle::BootstrapAddonPolicy::Default),
        std::nullopt,
    });
}

core::StatusOr<process::ProcessResult> RuntimeController::Run(
    const bottle::BottleMetadata& metadata,
    const std::filesystem::path& prefix,
    const std::filesystem::path& windows_executable,
    const std::vector<std::string>& arguments,
    const std::optional<std::filesystem::path>& working_directory)
{
    const auto descriptor = catalog_.Find(metadata.runtimeId);
    if (!descriptor.ok()) {
        return descriptor.status();
    }
    const core::Status runtime_status = ValidateRuntimeGuestSupport(descriptor.value());
    if (!runtime_status.ok()) {
        return runtime_status;
    }
    const core::Status prefix_status = ValidatePrefixForLaunch(prefix);
    if (!prefix_status.ok()) {
        return prefix_status;
    }
    const core::Status executable_status = ValidateWindowsExecutable(windows_executable);
    if (!executable_status.ok()) {
        return executable_status;
    }

    std::vector<std::string> wine_arguments{windows_executable.string()};
    wine_arguments.insert(wine_arguments.end(), arguments.begin(), arguments.end());
    core::Environment run_environment =
        WineEnvironment(prefix, false, metadata.bootstrapAddonPolicy);
    if (metadata.runtimeId.Value() == "wine-11.0-freetype") {
        run_environment.Set("WINEDLLOVERRIDES", "mscoree,mshtml=");
    }
    const core::Status graphics_status = ApplyBottleGraphicsSupport(
        prefix, metadata.runtimeId.Value(), run_environment);
    if (!graphics_status.ok()) {
        return graphics_status;
    }
    core::Environment cleanup_environment = run_environment;
    cleanup_environment.Remove(kDyldInjectionVariable);
    return process_runner_.Run(process::ProcessSpec{
        descriptor.value().wineExecutable,
        std::move(wine_arguments),
        run_environment,
        working_directory,
        process::ProcessCleanupSpec{
            descriptor.value().wineExecutable.parent_path() / "server/wineserver",
            {"-k"},
            std::move(cleanup_environment),
            std::nullopt,
        },
    });
}

}  // namespace awiline::runtime
