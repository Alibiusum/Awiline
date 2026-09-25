#include <charconv>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <thread>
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

volatile std::sig_atomic_t g_termination_requested = 0;

extern "C" void RecordTermination(int)
{
    g_termination_requested = 1;
}

int DelayedTerminationCleanup(const char* ready_path, const char* report_path, int delay_ms)
{
    struct sigaction action {};
    action.sa_handler = RecordTermination;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, nullptr) != 0 || !WriteMarker(ready_path)) {
        return 76;
    }
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds{5};
    while (g_termination_requested == 0) {
        if (std::chrono::steady_clock::now() >= deadline) {
            return 79;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds{10});
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{delay_ms});
    return WriteMarker(report_path) ? 0 : 77;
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

    if (argc == 5 && std::string_view{argv[1]} == "--delayed-termination-cleanup") {
        int delay_ms = 0;
        if (!ParseInt(argv[4], delay_ms) || delay_ms < 0) {
            return 78;
        }
        return DelayedTerminationCleanup(argv[2], argv[3], delay_ms);
    }

    return 69;
}
