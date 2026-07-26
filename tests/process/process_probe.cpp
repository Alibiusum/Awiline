#include <charconv>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <sys/types.h>
#include <unistd.h>

namespace {

bool ParseInt(std::string_view text, int& value)
{
    const char* begin = text.data();
    const char* end = text.data() + text.size();
    const auto result = std::from_chars(begin, end, value);
    return result.ec == std::errc{} && result.ptr == end;
}

bool WriteArguments(const char* path, int argc, char* argv[], int first_argument)
{
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    if (!output) {
        return false;
    }

    for (int index = first_argument; index < argc; ++index) {
        const std::string_view argument{argv[index]};
        output << "ARG " << argument.size() << ':';
        output.write(argument.data(), static_cast<std::streamsize>(argument.size()));
        output.put('\n');
    }
    return output.good();
}

bool WriteEnvironmentValue(const char* path, const char* key)
{
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    if (!output) {
        return false;
    }

    const char* value = std::getenv(key);
    if (value == nullptr) {
        output << "UNSET\n";
    } else {
        const std::string_view view{value};
        output << "VALUE " << view.size() << ':';
        output.write(view.data(), static_cast<std::streamsize>(view.size()));
        output.put('\n');
    }
    return output.good();
}

bool WriteCurrentDirectory(const char* path)
{
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    if (!output) {
        return false;
    }
    output << std::filesystem::current_path().string() << '\n';
    return output.good();
}

bool WriteMarker(const char* path)
{
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    if (!output) {
        return false;
    }
    output << "CLEANUP\n";
    return output.good();
}

int SpawnDescendantAndWait(const char* path)
{
    const pid_t descendant = fork();
    if (descendant == -1) {
        return 71;
    }
    if (descendant == 0) {
        for (;;) {
            pause();
        }
    }

    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    if (!output) {
        return 72;
    }
    output << getpid() << '\n' << descendant << '\n';
    output.close();
    if (!output) {
        return 73;
    }

    for (;;) {
        pause();
    }
}

}  // namespace

int main(int argc, char* argv[])
{
    if (argc == 3 && std::string_view{argv[1]} == "--exit") {
        int exit_code = 0;
        return ParseInt(argv[2], exit_code) ? exit_code : 64;
    }

    if (argc >= 3 && std::string_view{argv[1]} == "--report") {
        return WriteArguments(argv[2], argc, argv, 3) ? 0 : 65;
    }

    if (argc == 4 && std::string_view{argv[1]} == "--report-env") {
        return WriteEnvironmentValue(argv[2], argv[3]) ? 0 : 66;
    }

    if (argc == 3 && std::string_view{argv[1]} == "--report-cwd") {
        return WriteCurrentDirectory(argv[2]) ? 0 : 70;
    }

    if (argc == 3 && std::string_view{argv[1]} == "--raise-signal") {
        int signal_number = 0;
        if (!ParseInt(argv[2], signal_number)) {
            return 67;
        }
        std::raise(signal_number);
        return 68;
    }

    if (argc == 3 && std::string_view{argv[1]} == "--write-marker") {
        return WriteMarker(argv[2]) ? 0 : 74;
    }

    if (argc == 3 && std::string_view{argv[1]} == "--spawn-descendant-and-wait") {
        return SpawnDescendantAndWait(argv[2]);
    }

    return 69;
}
