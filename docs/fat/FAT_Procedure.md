# TK-101 Tailings Sump Pump Station: Factory Acceptance Test (FAT)

**System:** CODESYS Control Win V3 soft PLC + Python plant model (software-in-the-loop) + Python HMI
**Logic version:** see Git commit hash ____________   **Tested by:** ____________   **Date:** ____________

## Pre-test conditions
- PLC in RUN, `plant_sim.py` and `hmi.py` running, HMI shows "Connected" and "Plant model: Python plant_sim.py".
- Mode AUTO, SP = 2.00 m, Kp = 5, Ti = 120 s, no fault injection ticked, no alarms active.
- For each test, save a screenshot of the HMI as `docs/fat/T<n>.png` at the point marked 📷.

## Test record

| ID | Test | Steps | Expected result | Result | Notes |
|----|------|-------|-----------------|--------|-------|
| T1 | Normal level control | Start from pre-test conditions. Wait 5 min. | Lead pump RUNNING; level within ±0.10 m of SP; speed steady 60–80 %; no alarms. 📷 | ☐ Pass ☐ Fail | |
| T2 | Setpoint change | Set SP = 2.50 m. Wait 5 min. Then set SP = 2.00 m. | Level moves to new SP, overshoot < 0.15 m, settles within 5 min; pump speed falls then recovers. 📷 trend | ☐ Pass ☐ Fail | |
| T3 | Lag pump start / stop | Tick **Inflow surge**. Wait ~2 min. Untick. Wait ~1 min. | Lead ramps to 100 %; lag starts ~20 s after lead ≥95 % with level > SP+0.3 m; both pumps share load. After surge removed, lag stops ~30 s after output < 55 %. 📷 both running | ☐ Pass ☐ Fail | |
| T4 | Lead pump failure and automatic failover | Tick **P-101A VFD fault**. Wait 30 s. Untick, press **RESET**, then **ACK ALL**. | P-101A TRIPPED, trip "Motor/VFD fault"; alarm P-101A tripped (MED) flashing; P-101B becomes LEAD and starts within 2 s; level held near SP. After reset P-101A shows STOPPED / LAG. 📷 | ☐ Pass ☐ Fail | |
| T5 | Motor overcurrent trip | Make P-101A lead (wait for rotation or repeat T4 on B). Tick **P-101A overload**. Untick, RESET, ACK. | Current > 100 A for 1 s trips P-101A, trip "Overcurrent"; standby pump takes over. 📷 | ☐ Pass ☐ Fail | |
| T6 | Plugged discharge line | Tick **Plug discharge line**. Wait 30 s. Untick, RESET, ACK. | Flow drops < 150 m³/h; FAL-101 (MED) after 5 s; running pump trips on "Low discharge flow" after 10 s; standby starts and also trips (common header plugged); pressure rises on plug. After clearing and reset, control recovers. 📷 | ☐ Pass ☐ Fail | |
| T7 | High-high level and inlet diversion | Tick **Close HV-101B** and **Inflow surge**. Wait until level > 3.6 m. Untick both. When level < 3.1 m press **RESET**. | HV-101B not open (LOW); LAH-101 (MED) at 3.2 m; LAHH-101 (HIGH) at 3.6 m; XV-100 closes ("CLOSED - DIVERTING"); available pump at 100 %; level falls. XV-100 stays closed until RESET below LAH, then reopens and PID resumes. 📷 at diversion | ☐ Pass ☐ Fail | |
| T8 | Level transmitter failure | Tick **LT-101 signal failure**. Wait 30 s. Untick. ACK. | LT-101 BAD PV shown; LT-101 signal failure (HIGH); PID output frozen at last value; pump keeps running (no spurious stop); level alarms suppressed. Control recovers on untick. 📷 | ☐ Pass ☐ Fail | |
| T9 | Low-low level, dry-run protection | Press **MANUAL**. Set P-101A man speed 100, **START** P-101A. Watch level fall. Press **AUTO** after the interlock. | LAL-101 (LOW) at 0.8 m; LALL-101 (HIGH) at 0.5 m; "DRY-RUN INTERLOCK ACTIVE"; P-101A stops and cannot be restarted until level > 0.6 m. In AUTO, lead restarts above 1.5 m. 📷 | ☐ Pass ☐ Fail | |
| T10 | Duty rotation | From T1, leave running ≥ 10 min of lead run time. | Lead swaps to the other pump (rRotateTime_s = 600 s); run hours accumulate on both; duty split bar moves towards 50/50. 📷 | ☐ Pass ☐ Fail | |
| T11 | Alarm handling (ISA-18.2) | During any test, observe alarm list before and after ACK ALL, and after the condition clears. | New alarms flash (ACTIVE UNACK); ACK stops flashing (ACTIVE); cleared but unacked alarms show RTN UNACK until acknowledged; list sorted by priority. | ☐ Pass ☐ Fail | |
| T12 | Bumpless auto/manual transfer | In AUTO with lead running, press MANUAL, then AUTO. | Pump speed does not jump on either transfer (manual speed tracks auto speed; PID integral preloaded). 📷 trend | ☐ Pass ☐ Fail | |

## Punch list
| # | Issue found | Fix | Retest |
|---|-------------|-----|--------|
| | | | |

## Sign-off
All tests passed / punch items closed: ☐   Signature: ____________
