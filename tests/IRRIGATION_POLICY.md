# AGROCORE V2 irrigation policy — host test

A standalone C++11 policy with no Arduino dependencies. This archive adds new
files; it does not replace the existing sketch or wire a relay. From project root:

```
c++ -std=c++11 -Wall -Wextra -Werror tests/test_irrigation_policy.cpp -o /tmp/agrocore-policy-test
/tmp/agrocore-policy-test
```

The policy assumes a shared pump that can water both monitored zones. It starts
when either soil index is below 30%, continues in the middle band while both
zones are below 50%, and stops when either reaches 50%. That conservative guard
can leave a drier zone underserved; independent watering requires verified
plumbing and appropriate additional actuators. These are relative calibrated
sensor percentages, not volumetric water content.

Other bench defaults: rain index >=20% or tank <=20% blocks irrigation; invalid
or stale readings stop requests; ten seconds max requested run, thirty seconds
cooldown. Timeout remains latched in this policy object until acknowledgement.
A power reset loses the in-memory latch. All timings and thresholds require
physical validation. The sensor adapter must supply accurate validity and sample
timestamps; this policy alone cannot diagnose every sensor fault or enforce a
physical cutoff. The firmware must evaluate the policy frequently independent
of networking, drive the relay safely, and use suitable hardware protections.
No pump or real ESP32 has been tested by this host test.
