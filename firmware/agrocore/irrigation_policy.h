#pragma once

#include <cmath>
#include <cstdint>

namespace agrocore {

// Bench defaults only. Tune after characterizing actual soil and water delivery.
struct PolicyConfig {
    float dry = 30.0f;
    float wet = 50.0f;
    float rain = 20.0f;
    float minimumTank = 20.0f;
    uint32_t maxRunMs = 10000;
    uint32_t cooldownMs = 30000;
    uint32_t maxSampleAgeMs = 3000;
};

struct Sample {
    float zone1;
    float zone2;
    float rain;
    float tank;
    bool sensorsValid;
    uint32_t sampledAtMs;
};

enum class Reason {
    InvalidConfig, InvalidSensor, StaleSample, LowReservoir,
    RainDetected, WetZoneGuard, RuntimeLimitLatched,
    Cooldown, IrrigationStarted, IrrigationContinues, Monitoring
};

struct Decision {
    bool requestPump;
    Reason reason;
};

inline bool percentValid(float v) {
    return std::isfinite(v) && v >= 0.0f && v <= 100.0f;
}

inline const char* reasonName(Reason r) {
    switch (r) {
        case Reason::InvalidConfig: return "INVALID_CONFIG";
        case Reason::InvalidSensor: return "INVALID_SENSOR";
        case Reason::StaleSample: return "STALE_SAMPLE";
        case Reason::LowReservoir: return "LOW_RESERVOIR";
        case Reason::RainDetected: return "RAIN_DETECTED";
        case Reason::WetZoneGuard: return "WET_ZONE_GUARD";
        case Reason::RuntimeLimitLatched: return "RUNTIME_LIMIT_LATCHED";
        case Reason::Cooldown: return "COOLDOWN";
        case Reason::IrrigationStarted: return "IRRIGATION_STARTED";
        case Reason::IrrigationContinues: return "IRRIGATION_CONTINUES";
        case Reason::Monitoring: return "MONITORING";
    }
    return "UNKNOWN";
}

class IrrigationPolicy {
public:
    explicit IrrigationPolicy(PolicyConfig config = PolicyConfig()) : config_(config) {}

    Decision update(const Sample& s, uint32_t now) {
        if (!validConfig()) return stop(Reason::InvalidConfig, now);
        // Latch a timeout even if another unsafe condition also occurs.
        if (running_ && elapsed(now, startedAt_) >= config_.maxRunMs) {
            timeoutLatched_ = true;
        }
        if (timeoutLatched_) return stop(Reason::RuntimeLimitLatched, now);
        if (!s.sensorsValid || !percentValid(s.zone1) || !percentValid(s.zone2) ||
            !percentValid(s.rain) || !percentValid(s.tank)) {
            return stop(Reason::InvalidSensor, now);
        }
        if (elapsed(now, s.sampledAtMs) >= config_.maxSampleAgeMs) {
            return stop(Reason::StaleSample, now);
        }
        if (s.tank <= config_.minimumTank) return stop(Reason::LowReservoir, now);
        if (s.rain >= config_.rain) return stop(Reason::RainDetected, now);

        // Shared pump assumption: never intentionally irrigate if either
        // measured zone has already reached the upper moisture threshold.
        if (s.zone1 >= config_.wet || s.zone2 >= config_.wet) {
            return stop(Reason::WetZoneGuard, now);
        }
        // Hysteresis: keep the request active through the middle band.
        if (running_) return {true, Reason::IrrigationContinues};
        if (hasStopped_ && elapsed(now, stoppedAt_) < config_.cooldownMs) {
            return {false, Reason::Cooldown};
        }
        if (s.zone1 < config_.dry || s.zone2 < config_.dry) {
            running_ = true;
            startedAt_ = now;
            return {true, Reason::IrrigationStarted};
        }
        return {false, Reason::Monitoring};
    }

    // Explicit acknowledgement after investigating the fault; not a pump-on
    // override. A subsequent update must still satisfy all safety checks.
    bool acknowledgeTimeout() {
        if (running_ || !timeoutLatched_) return false;
        timeoutLatched_ = false;
        return true;
    }

private:
    PolicyConfig config_;
    bool running_ = false;
    bool hasStopped_ = false;
    bool timeoutLatched_ = false;
    uint32_t startedAt_ = 0;
    uint32_t stoppedAt_ = 0;

    static uint32_t elapsed(uint32_t now, uint32_t then) { return now - then; }

    bool validConfig() const {
        return percentValid(config_.dry) && percentValid(config_.wet) &&
            config_.dry < config_.wet && percentValid(config_.rain) &&
            percentValid(config_.minimumTank) && config_.maxRunMs > 0 &&
            config_.cooldownMs > 0 && config_.maxSampleAgeMs > 0 &&
            config_.maxRunMs < 0x80000000UL && config_.cooldownMs < 0x80000000UL &&
            config_.maxSampleAgeMs < 0x80000000UL;
    }

    Decision stop(Reason reason, uint32_t now) {
        if (running_) {
            running_ = false;
            hasStopped_ = true;
            stoppedAt_ = now;
        }
        return {false, reason};
    }
};

}  // namespace agrocore
