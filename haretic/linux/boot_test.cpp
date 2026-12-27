#include "boot/Control.h"

#include <iostream>
#include <stdexcept>

namespace {
using namespace haretic::boot;

void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

void failed(const Result& result, const char* detail) {
    check(!result && result.error.find(detail) != std::string::npos, detail);
}

Record initialRecord() {
    Record record{};
    record[4] = 'B';
    record[5] = 'C';
    record[6] = 'A';
    record[7] = 'B';
    record[8] = 1;
    record[9] = 0x82;
    record[12] = 0x9f;
    record[13] = 0x55;
    record[14] = 0x3e;
    record[15] = 0xab;
    record[20] = 1;
    record[27] = 0xfc;
    Control::Seal(&record);
    return record;
}

struct Memory final : Storage {
    Record record = initialRecord();
    uint8_t config = 0xcf;
    std::string calls;
    // One character per operation. Failures can occur after a write takes effect.
    std::string faults;

    char step(char operation) {
        calls += operation;
        return calls.size() <= faults.size() ? faults[calls.size() - 1] : '.';
    }

    bool ReadRecord(Record* out) override {
        if (step('r') == 'F') return false;
        *out = record;
        return true;
    }

    bool WriteRecord(const Record& next) override {
        const char fault = step('w');
        if (fault == 'F') return false;
        record = next;
        if (fault == 'T') record[12] ^= 1;
        return record == next;
    }

    bool ReadBootConfig(uint8_t* out) override {
        const char fault = step('c');
        if (fault == 'F') return false;
        *out = fault == 'M' ? config ^ 1 : config;
        return true;
    }

    bool WriteBootConfig(uint8_t next) override {
        const char fault = step('s');
        if (fault == 'F') return false;
        config = next;
        return fault != 'A';
    }

    std::string Error() const override { return "synthetic fault"; }
};

void validationTests() {
    Record vector{};
    for (unsigned i = 0; i < 28; ++i) vector[i] = i;
    check(Control::Crc(vector) == 0xd708085dU, "CRC-32 reference");
    const auto valid = initialRecord();
    for (unsigned i = 0; i < 32; ++i) {
        Record corrupt = valid;
        corrupt[i] ^= 1;
        check(!Control::Valid(corrupt), "corrupt byte accepted");
    }
    for (unsigned i : {4U, 5U, 6U, 7U, 8U, 9U}) {
        Memory store;
        store.record[i] ^= 1;
        Control::Seal(&store.record);
        Control control(store, 0);
        failed(control.SetActive(1), "Invalid boot record");
        failed(control.MarkSuccessful(), "Invalid boot record");
        failed(control.SetUnbootable(0), "Invalid boot record");
        check(store.calls == "rrr", "invalid record caused mutation");
    }
    Memory store;
    Control control(store, 0);
    Control badCurrent(store, 2);
    bool value = false;
    check(!Control::ValidSlot(-1) && Control::ValidSlot(0) && Control::ValidSlot(1) &&
          !Control::ValidSlot(2), "slot bounds");
    failed(control.SetActive(2), "Invalid slot");
    failed(control.SetUnbootable(~0U), "Invalid slot");
    failed(control.Bootable(2, &value), "Invalid slot");
    failed(control.Successful(2, &value), "Invalid slot");
    failed(badCurrent.MarkSuccessful(), "Invalid current slot");
    check(store.calls.empty(), "invalid slot accessed storage");
    for (const char* fault : {"F", ".F"}) {
        Memory broken;
        broken.faults = fault;
        Control policy(broken, 0);
        failed(policy.SetActive(1), "synthetic fault");
        check(broken.calls == (fault[0] == 'F' ? "r" : "rc"), "read failure caused mutation");
    }
    for (unsigned region : {0U, 3U, 4U, 5U, 6U, 7U}) {
        Memory invalid;
        invalid.config = static_cast<uint8_t>(region << 3);
        Control policy(invalid, 0);
        failed(policy.SetActive(1), "not configured");
        check(invalid.calls == "rc", "invalid selector caused mutation");
    }
}

Record activated() {
    auto expected = initialRecord();
    expected[12] = 0x9e;
    expected[14] = 0x6f;
    expected[15] = 0xaa;
    Control::Seal(&expected);
    return expected;
}

void policyTests() {
    Memory store;
    Control control(store, 0);
    unsigned active = 2;
    bool value = false;
    check(control.Active(&active) && active == 0, "initial priority");
    check(control.Successful(0, &value) && value, "successful slot");
    check(control.Bootable(1, &value) && value, "pending slot");
    check(control.Successful(1, &value) && !value, "pending success bit");
    store.calls.clear();
    check(control.SetActive(1) && store.calls == "rcwsc" &&
          store.record == activated() && store.config == 0xd7, "switch to B");
    check(control.Active(&active) && active == 1, "new priority");
    store.calls.clear();
    check(control.SetActive(1) && store.calls == "rc", "repeat activation");
    Control runningB(store, 1);
    auto expected = activated();
    expected[14] = 0x9f;
    expected[20] = 0;
    Control::Seal(&expected);
    store.calls.clear();
    check(runningB.MarkSuccessful() && store.record == expected && store.calls == "rw",
          "atomic success and avbbctl clear");
    check(runningB.MarkSuccessful() && store.calls == "rwr", "repeat success");
    check(runningB.SetUnbootable(1).ok, "set unbootable");
    check(runningB.Bootable(1, &value).ok && !value, "clear retries");
    check(runningB.Successful(1, &value).ok && !value, "clear success");
    check(store.record[14] == 0x0f && Control::Valid(store.record), "preserve priority");
    // Active reports priority even when the highest-priority slot cannot boot.
    check(runningB.Active(&active) && active == 1, "priority independent of bootability");
    check(runningB.SetActive(0) && store.config == 0xcf && store.record[12] == 0xef &&
          store.record[13] == 0x54 && store.record[14] == 0x0e, "switch back to A");
    Memory tied;
    tied.record[12] = 0x9e;
    Control::Seal(&tied.record);
    Control currentB(tied, 1);
    check(currentB.Active(&active) && active == 1, "tie favors current slot");
    check(currentB.SetActive(1) && tied.record[15] == 0xab, "preserve current slot flag");
}

void rollbackTests() {
    for (bool mark : {true, false}) {
        Memory store;
        store.faults = ".T";
        Control control(store, 0);
        failed(mark ? control.MarkSuccessful() : control.SetUnbootable(0),
               "original record restored");
        check(store.calls == "rww" && store.record == initialRecord(), "metadata rollback");
    }
    auto verify = [](const char* faults, const char* calls, const char* detail,
                     const Record& expected, uint8_t config) {
        Memory store;
        store.faults = faults;
        Control control(store, 0);
        failed(control.SetActive(1), detail);
        check(store.calls == calls && store.record == expected && store.config == config,
              faults);
    };
    const auto before = initialRecord();
    const auto next = activated();
    verify("..F", "rcww", "original record restored", before, 0xcf);
    verify("..T", "rcww", "original record restored", before, 0xcf);
    auto torn = next;
    torn[12] ^= 1;
    verify("..TF", "rcww", "record restoration also failed", torn, 0xcf);
    verify("...F", "rcwsscw", "original region and record restored", before, 0xcf);
    verify("...A", "rcwsscw", "original region and record restored", before, 0xcf);
    verify("....F", "rcwscscw", "original region and record restored", before, 0xcf);
    verify("....M", "rcwscscw", "original region and record restored", before, 0xcf);
    verify("...AF", "rcwss", "recovery required", next, 0xd7);
    verify("...A.F", "rcwssc", "recovery required", next, 0xcf);
    verify("...A.M", "rcwssc", "recovery required", next, 0xcf);
    verify("...A..F", "rcwsscw", "metadata restoration failed", next, 0xcf);
}
}  // namespace

int main() {
    try {
        validationTests();
        policyTests();
        rollbackTests();
        std::cout << "PASS_HOST synthetic A/B validation, slot policy and rollback\n";
    } catch (const std::exception& error) {
        std::cerr << "FAIL_HOST " << error.what() << '\n';
        return 1;
    }
}
