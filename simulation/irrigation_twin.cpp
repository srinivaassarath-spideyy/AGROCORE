// Illustrative bench-scale shared-pump simulation, not a calibrated field model.
// Uses the exact header tested by tests/test_irrigation_policy.cpp.
#include "../firmware/agrocore/irrigation_policy.h"
#include <algorithm>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

namespace {
constexpr int duration = 300;
constexpr double capacity = 10.0;
constexpr double flowPerSecond = 3.0 / 60.0;
struct Scenario {
    const char* name;
    double z1, z2, tankLiters, gain1, gain2;
    int rainStart, rainEnd, invalidTankStart, staleStart, stuckStart, invalidSoilStart;
};
const std::vector<Scenario> scenarios = {
    {"balanced_dry", 26, 27, 9, .85, .90, -1, -1, -1, -1, -1, -1},
    {"uneven_zones", 24, 49, 9, .75, 1.00, -1, -1, -1, -1, -1, -1},
    {"already_wet", 25, 62, 9, .75, .90, -1, -1, -1, -1, -1, -1},
    {"rain_arrival", 21, 23, 9, .80, .90, 4, 100, -1, -1, -1, -1},
    {"low_reservoir", 24, 25, 2.15, .60, .65, -1, -1, -1, -1, -1, -1},
    {"tank_sensor_failure", 20, 21, 9, .70, .75, -1, -1, 4, -1, -1, -1},
    {"stale_sensor_sample", 22, 24, 9, .65, .70, -1, -1, -1, 4, -1, -1},
    {"stuck_dry_sensor", 27, 28, 9, .80, .85, -1, -1, -1, -1, 0, -1},
    {"soil_sensor_invalid", 23, 25, 9, .75, .80, -1, -1, -1, -1, -1, 4},
    {"slow_infiltration", 24, 25, 9, .12, .14, -1, -1, -1, -1, -1, -1},
    {"healthy_idle", 43, 44, 9, .75, .85, -1, -1, -1, -1, -1, -1},
};

double clip(double v) { return std::max(0.0, std::min(100.0, v)); }
bool activeFrom(int t, int start) { return start >= 0 && t >= start; }

// Exact V1 comparisons/order from the reviewed sketch, simplified only by
// ignoring strings/relay side effects. No extra safety features are attributed
// to V1. Stale/invalid soil readings remain numeric, as in that firmware.
agrocore::Decision baseline(const agrocore::Sample& s, bool tankValid) {
    using agrocore::Reason;
    if (!tankValid) return {false, Reason::InvalidSensor};
    if (s.tank < 20.0f) return {false, Reason::LowReservoir};
    if (s.rain > 20.0f) return {false, Reason::RainDetected};
    if (s.zone1 < 30.0f || s.zone2 < 30.0f) return {true, Reason::IrrigationStarted};
    return {false, Reason::Monitoring};
}

void run(const Scenario& sc, bool upgraded) {
    agrocore::IrrigationPolicy policy;
    double z1 = sc.z1, z2 = sc.z2, tank = sc.tankLiters;
    agrocore::Sample sample{0, 0, 0, 0, false, 0};
    bool sampledTankValid = true;
    for (int t = 0; t < duration; ++t) {
        const auto now = static_cast<uint32_t>(t * 1000);
        const bool raining = activeFrom(t, sc.rainStart) && t < sc.rainEnd;
        const double rainIndex = raining ? 55 : 0;
        const bool tankValid = !activeFrom(t, sc.invalidTankStart);
        const bool soilValid = !activeFrom(t, sc.invalidSoilStart);
        if (!activeFrom(t, sc.staleStart)) {
            sampledTankValid = tankValid;
            sample = {static_cast<float>((activeFrom(t, sc.stuckStart) || !soilValid) ? 12 : z1),
                      static_cast<float>(z2), static_cast<float>(rainIndex),
                      static_cast<float>(tankValid ? 100 * tank / capacity : -1),
                      tankValid && soilValid, now};
        }
        const auto d = upgraded ? policy.update(sample, now) : baseline(sample, sampledTankValid);
        const double delivered = d.requestPump ? std::min(tank, flowPerSecond) : 0;
        const double nextTank = std::max(0.0, tank - delivered);
        // Invented response coefficients for a small, fast-response bench model.
        // No irrigation when no water remains, even if the request is still ON.
        const double fraction = delivered / flowPerSecond;
        const double nextZ1 = clip(z1 - .014 + sc.gain1 * fraction + (raining ? .24 : 0));
        const double nextZ2 = clip(z2 - .019 + sc.gain2 * fraction + (raining ? .27 : 0));
        std::cout << sc.name << ',' << (upgraded ? "v2_policy" : "v1_rule") << ',' << t
                  << ',' << z1 << ',' << z2 << ',' << tank << ',' << rainIndex
                  << ',' << sample.zone1 << ',' << sample.zone2 << ',' << sample.tank
                  << ',' << sample.rain << ',' << (now-sample.sampledAtMs)/1000.0
                  << ',' << (tankValid ? 1 : 0) << ',' << (soilValid ? 1 : 0)
                  << ',' << (d.requestPump ? 1 : 0) << ',' << agrocore::reasonName(d.reason)
                  << ',' << delivered << ',' << nextZ1 << ',' << nextZ2 << ',' << nextTank << '\n';
        z1 = nextZ1; z2 = nextZ2; tank = nextTank;
    }
}
} // namespace

int main() {
    std::cout << std::fixed << std::setprecision(9);
    std::cout << "scenario,controller,time_s,zone1_true,zone2_true,tank_liters,rain_true,"
                 "zone1_reported,zone2_reported,tank_reported_percent,rain_reported,"
                 "sample_age_seconds,tank_valid,soil_valid,pump_requested,reason,"
                 "simulated_water_liters,next_zone1_true,next_zone2_true,next_tank_liters\n";
    for (const auto& sc : scenarios) { run(sc, false); run(sc, true); }
}
