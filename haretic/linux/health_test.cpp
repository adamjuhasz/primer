#include "charging/native/choice.h"
#include "health/Readiness.h"

#include <cerrno>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <unistd.h>

namespace {
namespace fs = std::filesystem;
using namespace r1::health;
using namespace std::chrono_literals;

void check(bool passed, const char* message) {
    if (!passed) throw std::runtime_error(message);
}

struct Fixture {
    fs::path root;
    Fixture() {
        char pattern[] = "/tmp/primer-health-XXXXXX";
        check(mkdtemp(pattern) != nullptr, "mkdtemp");
        root = pattern;
    }
    ~Fixture() {
        std::error_code error;
        fs::remove_all(root, error);
    }
};

void writeAttribute(const fs::path& path, const std::string& value) {
    std::ofstream file(path);
    file << value;
    file.close();
    check(file.good(), "write fixture");
}

void identityTests() {
    Fixture fixture;
    const auto root = fixture.root;
    const auto supply = root / "devices/platform/battery";
    const auto link = root / "class/power_supply/mt6357-battery";
    const auto driver = root / "bus/platform/drivers/mt6357-gauge";
    fs::create_directories(supply / "device");
    fs::create_directories(link.parent_path());
    fs::create_directories(driver);
    fs::create_directory_symlink(driver, supply / "device/driver");
    writeAttribute(supply / "type", "Battery\n");
    writeAttribute(supply / "present", "1\n");
    Identity identity{};
    auto read = [&] { return ReadIdentity(root.string(), &identity).error; };
    check(read() == ENOENT, "missing supply");
    fs::create_directory_symlink(supply, link);
    check(read() == 0 && identity.path == fs::canonical(supply).string(), "valid battery");
    const auto original = identity;
    writeAttribute(supply / "type", "USB");
    check(read() == ENODEV, "wrong type");
    writeAttribute(supply / "type", "Battery");
    for (const char* value : {"0", "", "01", "1 ", "1\n\n", "2"}) {
        writeAttribute(supply / "present", value);
        check(read() == ENODEV, "invalid present");
    }
    writeAttribute(supply / "present", std::string(128, '1'));
    check(read() == ENODEV, "128 bytes fit");
    writeAttribute(supply / "present", std::string(129, '1'));
    check(read() == EOVERFLOW, "oversized attribute");
    fs::remove(supply / "present");
    check(read() == ENOENT, "missing present");
    writeAttribute(root / "value", "1");
    fs::create_symlink(root / "value", supply / "present");
    check(read() == ELOOP, "symlink attribute");
    fs::remove(supply / "present");
    writeAttribute(supply / "present", "1");
    fs::remove(supply / "device/driver");
    check(read() == ENOENT, "missing driver");
    fs::create_directory_symlink(driver.parent_path(), supply / "device/driver");
    check(read() == ENODEV, "wrong driver");
    fs::remove(supply / "device/driver");
    fs::create_directory_symlink(driver, supply / "device/driver");
    fs::rename(supply, root / "devices-other");
    fs::remove(link);
    fs::create_directory_symlink(root / "devices-other", link);
    check(read() == ENODEV && identity == original, "outside devices or overwritten identity");
    fs::create_directories(supply);
    fs::rename(root / "devices-other/device", supply / "device");
    writeAttribute(supply / "type", "Battery");
    writeAttribute(supply / "present", "1");
    fs::remove(link);
    fs::create_directory_symlink(supply, link);
    check(read() == 0 && !(identity == original), "replacement inode");
}

struct FakeOps : ReadinessOps {
    Clock::time_point now{};
    Clock::duration latency{};
    std::vector<Result> attempts;
    size_t count = 0;
    std::vector<Clock::duration> sleeps;
    std::vector<Result> reports;
    Clock::time_point Now() override { return now; }
    void Sleep(Clock::duration duration) override {
        check(duration > 0ms && duration <= 100ms, "invalid retry delay");
        sleeps.push_back(duration);
        now += duration;
    }
    Result Attempt() override {
        now += latency;
        return attempts.at(count++);
    }
    void Report(const Result& result) override { reports.push_back(result); }
};

void readinessTests() {
    FakeOps empty;
    check(WaitUntilReady(empty, 0s).error == ETIMEDOUT && empty.count == 0, "zero budget");
    FakeOps retry;
    retry.attempts = {{ENOENT, "missing"}, {ENOENT, "missing"}, {ENOENT, "driver"},
                      {ENODEV, "driver"}, {}};
    check(WaitUntilReady(retry, 1s).error == 0 && retry.count == 5 &&
          retry.reports.size() == 3 && retry.now == Clock::time_point{} + 400ms,
          "retry and deduplicate reports");
    FakeOps timeout;
    timeout.latency = 25ms;
    timeout.attempts.assign(8, {ENODEV, "absent"});
    const auto result = WaitUntilReady(timeout, 1s);
    check(result.error == ETIMEDOUT && result.detail.find("absent") != std::string::npos &&
          timeout.count == 8 && timeout.reports.size() == 1, "persistent failure");
    for (auto delay : {999ms, 1000ms, 1001ms}) {
        FakeOps late;
        late.latency = delay;
        late.attempts = {{}};
        check(WaitUntilReady(late, 1s).error == (delay < 1s ? 0 : ETIMEDOUT) &&
              late.sleeps.empty(), "success deadline");
    }
    FakeOps clipped;
    clipped.latency = 975ms;
    clipped.attempts = {{ENODEV, "absent"}};
    check(WaitUntilReady(clipped, 1s).error == ETIMEDOUT &&
          clipped.sleeps == std::vector<Clock::duration>{25ms}, "clip final sleep");
}

void choiceTests() {
    check(r1::CurrentLimit("auto") == 1000000, "automatic limit");
    // Characterize upstream parsing only. Values above 1 C require separate policy.
    for (int ma : {500, 600, 700, 800, 900, 1000, 1200, 1500, 2000, 2500, 3000})
        check(r1::CurrentLimit(std::to_string(ma)) == ma * 1000, "charge limit units");
    for (const char* invalid : {"", "0", "-1", "AUTO", " 500", "500\n", "0500",
                                "1001", "999999999999", "unlimited"})
        check(r1::CurrentLimit(invalid) == -1, "malformed charge limit");
    check(r1::CurrentLimit(std::string_view("auto\0extra", 10)) == -1, "embedded NUL");
}
}  // namespace

int main() {
    try {
        identityTests();
        readinessTests();
        choiceTests();
        std::cout << "PASS_HOST synthetic battery identity, readiness deadlines and charge parsing\n";
    } catch (const std::exception& error) {
        std::cerr << "FAIL_HOST " << error.what() << '\n';
        return 1;
    }
}
