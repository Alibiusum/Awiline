#include "launcher/launch_plan.h"

#include "runtime/runtime_controller.h"

#include <algorithm>
#include <array>
#include <fstream>
#include <optional>
#include <regex>
#include <sstream>
#include <tuple>

namespace awiline::launcher {
namespace {

core::Status Invalid(std::string message)
{
    return {core::ErrorCode::InvalidData, std::move(message)};
}

std::optional<std::string> ReadSmallFile(const std::filesystem::path& path)
{
    std::error_code error;
    if (std::filesystem::is_symlink(path, error) || !std::filesystem::is_regular_file(path, error)
        || std::filesystem::file_size(path, error) > 64 * 1024 || error) {
        return std::nullopt;
    }
    std::ifstream input(path, std::ios::binary);
    if (!input) {
        return std::nullopt;
    }
    return std::string{std::istreambuf_iterator<char>{input}, std::istreambuf_iterator<char>{}};
}

// Product and repair receipts are flat JSON objects written by Awiline. Reject
// escapes that cannot be decoded here instead of guessing an executable path.
std::optional<std::string> JsonString(const std::string& json, std::string_view key)
{
    const std::regex field{"\\\"" + std::string{key} + "\\\"\\s*:\\s*\\\"((?:\\\\.|[^\\\"\\\\])*)\\\""};
    std::smatch match;
    if (!std::regex_search(json, match, field)) {
        return std::nullopt;
    }
    std::string decoded;
    const std::string raw = match[1].str();
    for (std::size_t index = 0; index < raw.size(); ++index) {
        if (raw[index] != '\\') {
            decoded += raw[index];
            continue;
        }
        if (++index == raw.size()) {
            return std::nullopt;
        }
        switch (raw[index]) {
        case '\\': decoded += '\\'; break;
        case '"': decoded += '"'; break;
        case '/': decoded += '/'; break;
        default: return std::nullopt;
        }
    }
    return decoded;
}

bool JsonTrue(const std::string& json, std::string_view key)
{
    return std::regex_search(json, std::regex{"\\\"" + std::string{key} + "\\\"\\s*:\\s*true\\s*(?:[,}])"});
}

std::optional<std::string> ConfValue(const std::string& text, std::string_view key)
{
    std::istringstream input{text};
    std::string line;
    const std::string prefix = std::string{key} + '=';
    while (std::getline(input, line)) {
        if (line.starts_with(prefix)) {
            return line.substr(prefix.size());
        }
    }
    return std::nullopt;
}

std::optional<std::string> MergeOverrides(std::string managed, const std::string& graphics)
{
    std::vector<std::string> names;
    std::string result = std::move(managed);
    if (!result.empty()) {
        names = {"mscoree", "mshtml"};
    }
    std::istringstream input{graphics};
    std::string entry;
    while (std::getline(input, entry, ';')) {
        const std::size_t equal = entry.find('=');
        if (equal == std::string::npos || equal == 0) {
            return std::nullopt;
        }
        std::istringstream keys{entry.substr(0, equal)};
        std::string name;
        while (std::getline(keys, name, ',')) {
            if (name.empty() || std::find(names.begin(), names.end(), name) != names.end()) {
                return std::nullopt;
            }
            names.push_back(name);
        }
        if (!result.empty()) {
            result += ';';
        }
        result += entry;
    }
    return result;
}

struct Registration {
    std::string id;
    std::string product;
    std::tuple<int, int, int, int, std::string> priority;
};

}  // namespace

core::StatusOr<RegisteredLaunchPlan> ResolveRegisteredLaunch(
    const core::Paths& paths,
    bottle::BottleManager& bottles,
    const runtime::RuntimeCatalog& runtimes,
    const std::string& requested_bottle,
    const std::filesystem::path& source_executable,
    const std::vector<std::string>& arguments)
{
    std::error_code error;
    const auto source = std::filesystem::canonical(source_executable, error);
    if (error || !std::filesystem::is_regular_file(source)) {
        return core::Status{core::ErrorCode::NotFound, "source executable is missing"};
    }
    std::optional<Registration> selected;
    std::filesystem::directory_iterator iterator{paths.BottlesRoot(), error};
    if (error == std::errc::no_such_file_or_directory) {
        return core::Status{core::ErrorCode::NotFound, "no registered product bottle"};
    }
    if (error) {
        return core::Status{core::ErrorCode::IoError, "cannot inspect registered bottles"};
    }
    for (const auto& entry : iterator) {
        if (entry.is_symlink() || !entry.is_directory()) {
            continue;
        }
        const auto product = ReadSmallFile(entry.path() / "product.json");
        if (!product) {
            continue;
        }
        const auto registered_source = JsonString(*product, "source_executable");
        if (!registered_source || std::filesystem::canonical(*registered_source, error) != source || error) {
            continue;
        }
        const std::string id = entry.path().filename().string();
        const auto repair = ReadSmallFile(entry.path() / "repair.json");
        const bool canonical = repair && JsonString(*repair, "rollback_bottle")
            && std::filesystem::path{*JsonString(*repair, "rollback_bottle")}.filename().string().starts_with(id + '-');
        Registration candidate{id, *product,
            {JsonTrue(*product, "external") ? 1 : 0, repair ? 1 : 0,
             canonical ? 1 : 0, id == requested_bottle ? 1 : 0, id}};
        if (!selected || candidate.priority > selected->priority) {
            selected = std::move(candidate);
        }
    }
    if (!selected) {
        return core::Status{core::ErrorCode::NotFound, "no registered product bottle"};
    }
    const auto id = bottle::BottleId::Parse(selected->id);
    if (!id.ok()) {
        return id.status();
    }
    const auto record = bottles.InspectBottle(id.value());
    if (!record.ok()) {
        return record.status();
    }
    if (record.value().state != bottle::BottleState::Ready) {
        return core::Status{core::ErrorCode::BottleNotReady, "registered bottle is not ready"};
    }
    const auto relative_text = JsonString(selected->product, "relative_executable");
    if (!relative_text) {
        return Invalid("product executable is missing");
    }
    const std::filesystem::path relative{*relative_text};
    if (relative.is_absolute() || relative.empty() || relative.begin()->string() != "drive_c"
        || std::find(relative.begin(), relative.end(), std::filesystem::path{".."}) != relative.end()
        || (!JsonTrue(selected->product, "external")
            && relative.lexically_normal().string().rfind("drive_c/awiline-app/", 0) != 0)) {
        return Invalid("product executable must stay inside its registered prefix");
    }
    const auto executable = record.value().prefix / relative;
    if (std::filesystem::is_symlink(executable, error) || !std::filesystem::is_regular_file(executable, error)) {
        return Invalid("registered executable is missing or linked");
    }
    const auto runtime = runtimes.Find(record.value().metadata.runtimeId);
    if (!runtime.ok()) {
        return runtime.status();
    }
    core::Environment environment = runtime::BuildControlledHostEnvironment();
    environment.Set("WINEPREFIX", record.value().prefix.string());
    // Production gameplay keeps errors while avoiding high-frequency routine FIXMEs.
    environment.Set("WINEDEBUG", "fixme-all");
    const auto runtime_id = record.value().metadata.runtimeId.Value();
    std::string managed = runtime_id == "wine-11.0-freetype" || runtime_id == "wine-11.0-ft-vulkan"
        ? "mscoree,mshtml=" : "";
    if (const auto repair = ReadSmallFile(record.value().root / "repair.json")) {
        if (JsonString(*repair, "runtime_id") != std::optional<std::string>{runtime_id}) {
            return Invalid("repair runtime does not match bottle metadata");
        }
        const auto selected_provider = JsonString(*repair, "selected");
        if (selected_provider && selected_provider->starts_with("graphics:")) {
            const auto graphics = record.value().root / "awiline-support/graphics";
            const auto provider = ReadSmallFile(graphics / "provider.json");
            const auto runtime_conf = ReadSmallFile(graphics / "runtime.conf");
            const auto moltenvk = graphics / "moltenvk/libMoltenVK.dylib";
            if (!provider || !runtime_conf || JsonString(*provider, "provider_id") != selected_provider
                || std::filesystem::is_symlink(moltenvk, error)
                || !std::filesystem::is_regular_file(moltenvk, error)) {
                return Invalid("graphics provider receipt is incomplete");
            }
            const auto overrides = JsonString(*provider, "dll_overrides");
            if (!overrides || ConfValue(*runtime_conf, "dll_overrides") != overrides) {
                return Invalid("graphics overrides do not match runtime receipt");
            }
            const auto merged = MergeOverrides(managed, *overrides);
            if (!merged) {
                return Invalid("graphics DLL overrides conflict with managed overrides");
            }
            environment.Set("WINEDLLOVERRIDES", *merged);
            environment.Set("DYLD_LIBRARY_PATH", moltenvk.parent_path().string());
        }
    }
    if (managed.size() && !environment.Contains("WINEDLLOVERRIDES")) {
        environment.Set("WINEDLLOVERRIDES", managed);
    }
    std::vector<std::string> wine_arguments{executable.string()};
    wine_arguments.insert(wine_arguments.end(), arguments.begin(), arguments.end());
    process::ProcessSpec spec{runtime.value().wineExecutable, std::move(wine_arguments), environment,
                              executable.parent_path(),
                              process::ProcessCleanupSpec{runtime.value().wineExecutable.parent_path()
                                  / "server/wineserver", {"-k"}, environment}};
    return RegisteredLaunchPlan{selected->id, std::move(spec)};
}

}  // namespace awiline::launcher
