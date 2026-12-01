# Test procedure

> **Automated execution:** all tests below are implemented in `python/run_fat.py`, which injects the
> faults over OPC UA, checks each acceptance criterion and writes `docs/fat/FAT_Report.md`.
> The manual steps are kept as the human-readable test specification.


## Pre-test conditions
- PLC in RUN, `plant_sim.py` and `hmi.py` running, HMI shows "Connected" and "Plant model: Python plant_sim.py".
- Mode AUTO, SP = 2.00 m, Kp = 5, Ti = 120 s, no fault injection ticked, no alarms active.
- Run continuously; between tests return to the pre-test state (faults off, RESET, ACK ALL, level ≈ SP).
- Before each test select it in the HMI **FAT test** list and press **START**; press **END** when done.
  Every operator command and fault injection is logged to `data/events_*.csv`; the historian logs all
  process values every second to `data/history_*.csv`.
- For each test, save a screenshot of the HMI as `docs/fat/T<n>.png` at the point marked 📷.
- After the session run `python plot_fat.py` to generate `docs/fat/T<n>_trend.png`, `overview.png`
  and `fat_summary.md` as objective evidence for each test.

## Test record

| ID | Test | Steps | Expected result | Result | Notes |
|----|------|-------|-----------------|--------|-------|
| T1 | Normal level control | Start from pre-test conditions. Wait 5 min. | Lead pump RUNNING; level within ±0.10 m of SP; speed steady 60–80 %; no alarms. 📷 | ☐ Pass ☐ Fail | |
| T2 | Setpoint change | Set SP = 2.50 m. Wait 5 min. Then set SP = 2.00 m. | Level moves to new SP, overshoot < 0.15 m, settles within 5 min; pump speed falls then recovers. 📷 trend | ☐ Pass ☐ Fail | |
| T3 | Lag pump start / stop | Tick **Inflow surge**. Wait ~2 min. Untick. Wait ~1 min. | Lead ramps to 100 %; lag starts ~20 s after lead ≥95 % with level > SP+0.3 m; both pumps share load. After surge removed, lag stops ~30 s after output < 55 %. 📷 both running | ☐ Pass ☐ Fail | |
| T4 | Lead pump failure and automatic failover | Tick **P-101A VFD fault**. Wait 30 s. Untick, press **RESET**, then **ACK ALL**. | P-101A TRIPPED, trip "Motor/VFD fault"; alarm P-101A tripped (MED) flashing; P-101B becomes LEAD and starts within 2 s; level held near SP. After reset P-101A shows STOPPED / LAG. 📷 | ☐ Pass ☐ Fail | |
| T5 | Motor overcurrent trip | Make P-101A lead (wait for rotation or repeat T4 on B). Tick **P-101A overload**. Untick, RESET, ACK. | Current > 100 A for 1 s trips P-101A, trip "Overcurrent"; standby pump takes over. 📷 | ☐ Pass ☐ Fail | |
| T6 | Plugged discharge line | Tick **Plug discharge line**. Wait 30 s. Untick, RESET, ACK. | Flow drops < 150 m³/h; FAL-101 (MED) after 5 s; running pump trips on "Low discharge flow" after 10 s; standby starts and also trips (common header plugged); pressure rises on plug. After clearing and reset, control recovers. 📷 | ☐ Pass ☐ Fail | |
| T7 | No pump available, high-high level, inlet diversion | With P-101A lead: tick **Close HV-101B**, **P-101A VFD fault** and **Inflow surge**. Wait until XV-100 closes. Untick all, press **RESET**. When level < 3.0 m wait 5 s, then press **RESET** again. | HV-101B not open (LOW) and No pump available (HIGH); LAH-101 (MED) at 3.2 m; LAHH-101 (HIGH) at 3.6 m; XV-100 closes ("CLOSED - DIVERTING") and level stops rising. After faults cleared both pumps run at 100 %; XV-100 stays latched closed below 3.0 m until the second RESET, then reopens. 📷 at diversion | ☐ Pass ☐ Fail | |
| T8 | Level transmitter failure | Tick **LT-101 signal failure**. Wait 30 s. Untick. ACK. | LT-101 BAD PV shown; LT-101 signal failure (HIGH); PID output frozen at last value; pump keeps running (no spurious stop); level alarms suppressed. Control recovers on untick. 📷 | ☐ Pass ☐ Fail | |
| T9 | Low-low level, dry-run protection | Press **MANUAL**. Set P-101A man speed 100, **START** P-101A. Watch level fall. Press **AUTO** after the interlock. | LAL-101 (LOW) at 0.8 m; LALL-101 (HIGH) at 0.5 m; "DRY-RUN INTERLOCK ACTIVE"; P-101A stops and cannot be restarted until level > 0.6 m. In AUTO, lead restarts above 1.5 m. 📷 | ☐ Pass ☐ Fail | |
| T10 | Duty rotation | From T1, leave running ≥ 10 min of lead run time. | Lead swaps to the other pump (rRotateTime_s = 600 s); run hours accumulate on both; duty split bar moves towards 50/50. 📷 | ☐ Pass ☐ Fail | |
| T11 | Alarm handling (ISA-18.2) | During any test, observe alarm list before and after ACK ALL, and after the condition clears. | New alarms flash (ACTIVE UNACK); ACK stops flashing (ACTIVE); cleared but unacked alarms show RTN UNACK until acknowledged; list sorted by priority. | ☐ Pass ☐ Fail | |
| T12 | Bumpless auto/manual transfer | In AUTO with lead running, press MANUAL, then AUTO. | Pump speed does not jump on either transfer (manual speed tracks auto speed; PID integral preloaded). 📷 trend | ☐ Pass ☐ Fail | |

## Issues found and fixed
| # | Issue found | Fix | Retest |
|---|-------------|-----|--------|
| F1 | Dry run: lag pump never stopped after a surge. Lag-stop threshold 55 % was inside the 51-55 % two-pump operating band at normal inflow. | Threshold raised to 60 % and made a parameter (`GVL_PAR.rLagStopSpeed`). | T3, T7 re-run: pass |
| F2 | Dry run: level noise x Kp gave up to ±2 % VFD speed jitter; bumpless-transfer check failed on noise. | 3 s first-order PV filter on LT-101 for LIC-101 (`GVL_PAR.rLevelFilterTime`). | T1, T12 re-run: pass |
| F3 | FAT run 1 (all 12 tests passed): historian review showed LIC-101 recovering in the wrong direction after the high-high event. Output fell from 60 % to the 30 % minimum while the level was 0.85 m above SP, and the level rose again (see `docs/findings/F3_before_T7_trend.png`). Root cause: the bumpless-transfer preload set the integral to about -115 % while both pumps were unavailable. | Integral clamped to the output range in `FB_PI` (preload and running). New T7 check: LIC-101 output ≥ 90 % while level > SP + 0.5 m after reset. | Full FAT run 3 |
| H1 | FAT run 2 (test harness): T4 failed because the runner pressed RESET in the same instant it cleared the simulated VFD fault. The PLC correctly ignored the reset because the fault was still present. | Runner presses RESET once a second until the trip clears (`reset_until`). | Run 3 |
| H2 | FAT run 2 (process): T7 failed again because the PLC was still running pre-F3 logic (the download was not repeated after the code change). | `GVL_PAR.iLogicRev` added. The runner refuses to start unless the PLC reports the expected revision and is in RUN. | Run 3 |

