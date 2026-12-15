#include "../firmware/agrocore/irrigation_policy.h"
#include <cstdlib>
#include <iostream>
#include <limits>

using namespace agrocore;

static int passed = 0;
static Sample sample(uint32_t now, float z1 = 25, float z2 = 35,
                     float rain = 0, float tank = 80, bool valid = true) {
    return {z1, z2, rain, tank, valid, now};
}
static void expect(const char* label, Decision got, bool pump, Reason reason) {
    if (got.requestPump != pump || got.reason != reason) {
        std::cerr << "FAIL: " << label << " got " << reasonName(got.reason)
                  << " pump=" << got.requestPump << '\n';
        std::exit(1);
    }
    ++passed;
    std::cout << "PASS: " << label << '\n';
}

int main() {
    {
        IrrigationPolicy p;
        expect("dry zone starts irrigation", p.update(sample(0), 0), true, Reason::IrrigationStarted);
        expect("middle band preserves irrigation", p.update(sample(1000, 36, 42), 1000), true, Reason::IrrigationContinues);
        expect("wet-zone threshold stops shared pump", p.update(sample(2000, 40, 50), 2000), false, Reason::WetZoneGuard);
        expect("cooldown blocks rapid restart", p.update(sample(3000), 3000), false, Reason::Cooldown);
        expect("restart after full cooldown", p.update(sample(32000), 32000), true, Reason::IrrigationStarted);
        expect("rain stops active request", p.update(sample(33000,25,35,20),33000),false,Reason::RainDetected);
    }
    {
        IrrigationPolicy p;
        expect("no start in middle band",p.update(sample(0,30,40),0),false,Reason::Monitoring);
        expect("dry plus wet zone blocks shared pump",p.update(sample(1,10,55),1),false,Reason::WetZoneGuard);
        expect("low reservoir blocks start",p.update(sample(2,25,35,0,20),2),false,Reason::LowReservoir);
        expect("invalid sensor blocks start",p.update(sample(3,25,35,0,80,false),3),false,Reason::InvalidSensor);
        expect("NaN rejected",p.update(sample(4,std::numeric_limits<float>::quiet_NaN()),4),false,Reason::InvalidSensor);
        expect("out-of-range tank rejected",p.update(sample(5,25,35,0,101),5),false,Reason::InvalidSensor);
        expect("stale sample rejected",p.update(sample(0),3000),false,Reason::StaleSample);
    }
    {
        IrrigationPolicy p;
        expect("runtime test begins",p.update(sample(0),0),true,Reason::IrrigationStarted);
        expect("runtime limit latches",p.update(sample(10000),10000),false,Reason::RuntimeLimitLatched);
        expect("timeout cannot auto-restart",p.update(sample(60000),60000),false,Reason::RuntimeLimitLatched);
        if (!p.acknowledgeTimeout()) return 1;
        expect("acknowledgement still checks reservoir",p.update(sample(60001,25,35,0,10),60001),false,Reason::LowReservoir);
        expect("safe restart after acknowledgement",p.update(sample(60002),60002),true,Reason::IrrigationStarted);
        expect("stale sample stops active request",p.update(sample(60002),63002),false,Reason::StaleSample);
    }
    {
        IrrigationPolicy p;
        const uint32_t nearWrap = 0xFFFFFFFFu - 500u;
        expect("clock rollover test begins",p.update(sample(nearWrap),nearWrap),true,Reason::IrrigationStarted);
        expect("clock rollover preserves elapsed time",p.update(sample(499),499),true,Reason::IrrigationContinues);
        expect("runtime limit works across rollover",p.update(sample(9499),9499),false,Reason::RuntimeLimitLatched);
    }
    {
        PolicyConfig cfg;
        cfg.wet=cfg.dry;
        IrrigationPolicy p(cfg);
        expect("invalid configuration fails closed",p.update(sample(0),0),false,Reason::InvalidConfig);
    }
    std::cout << "\n" << passed << " decision checks passed. No hardware accessed.\n";
}
