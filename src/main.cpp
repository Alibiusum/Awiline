#include <iostream>
#include <string_view>

namespace {

constexpr std::string_view kVersion = "0.0.3-dev";

}  // namespace

int main(int argc, char* argv[])
{
    if (argc == 2 && std::string_view{argv[1]} == "--version") {
        std::cout << "Awiline " << kVersion << '\n';
        return 0;
    }

    std::cerr << "Usage: awiline --version\n";
    return 2;
}
