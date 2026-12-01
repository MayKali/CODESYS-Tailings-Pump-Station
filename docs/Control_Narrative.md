# Control Narrative: TK-101 Tailings Sump Pump Station

| Document | TPS-CN-001 Rev B |
|---|---|
| Related drawings | [P&ID TPS-PID-001](PID_TK101.svg), [I/O list](IO_List.md), [Cause & effect](Cause_and_Effect.md), [Alarm rationalization](Alarm_Rationalization.md) |
| Controller | PLC-101, CODESYS Control Win V3 (IEC 61131-3), MainTask 100 ms |
| Status | Rev B: FAT findings F1-F3 incorporated |

## 1. Purpose
TK-101 collects tailings slurry (water, sand, clay, residual bitumen) from the extraction plant. Two variable-speed slurry pumps, P-101A and P-101B, transfer it to the tailings pond. The control system must:

1. hold the sump level near setpoint so the sump neither overflows nor runs dry;
2. share duty between the pumps and start the standby pump automatically on high demand or failure;
3. protect the pumps (dry run, plugged discharge, motor faults);
4. prevent an overflow (a reportable environmental release) by diverting inflow to the emergency pond;
5. alert the operator with prioritised, actionable alarms (ISA-18.2).

## 2. Process description
| Item | Value |
|---|---|
| Sump TK-101 | 12 m² cross-section, 0-4.0 m level range |
| Normal inflow | about 430 m³/h, slow swing ±60 m³/h; upset surge up to about 880 m³/h |
| Pumps P-101A/B | centrifugal slurry pumps on VFDs SC-101A/B, about 720 m³/h each at 100 % speed; no flow below about 25 % speed (static head) |
| Response time | at nominal inflow with no pump running, the level rises about 1 m every 100 s |

The small working volume relative to inflow means control must be continuous: from setpoint to overflow takes about 3-4 minutes with no pump running.

## 3. Operating modes
| Mode | Selected by | Behaviour |
|---|---|---|
| AUTO | HMI **AUTO** | LIC-101 sets pump speed; lead/lag sequence starts and stops pumps |
| MANUAL | HMI **MANUAL** | Operator starts and stops each pump and sets its speed. All trips and interlocks remain active. |

Transfers in both directions are bumpless: in AUTO the manual speed setpoint tracks the running speed, and on return to AUTO the controller integral is preloaded from the manual speed.

## 4. Level control (LIC-101)
* **PV:** LT-101 level, filtered by a 3 s first-order filter (`rLevelFilterTime`) to keep transmitter noise off the VFD speed reference (finding F2).
* **SP:** operator entry, default 2.00 m (limits 1.0-3.0 m).
* **Action:** direct (level above SP → speed up). PI, Kp = 5 %/%, Ti = 120 s (lambda tuning for an integrating process).
* **Output:** 30-100 % (VFD minimum speed to full speed) to the lead pump, and to the lag pump when it runs (both share one speed).
* **Anti-windup:** conditional integration plus clamping of the integral to the output range (finding F3).
* **Bad PV:** if LT-101 is out of range (< -0.2 m or > 4.2 m, i.e. a broken 4-20 mA loop) the output is frozen at its last value and the pumps keep running in their current state.

## 5. Lead / lag sequence (AUTO)
| Action | Condition |
|---|---|
| Lead start | level > 1.5 m (`rLeadStart`) |
| Lead stop | level < 0.9 m (`rLeadStop`) |
| Lag start | LIC-101 output ≥ 95 % (`rLagStartSpeed`) **and** level > SP + 0.3 m, both for 20 s |
| Lag stop | LIC-101 output < 60 % (`rLagStopSpeed`) for 30 s, or lead stop |
| Failover | lead not available (tripped, suction closed) and lag available → lag becomes lead immediately |
| Duty rotation | lead run time since last swap ≥ `rRotateTime_s` (600 s in the demo; 24 h in a real plant) and lag not running → swap |

Finding F1: the lag-stop threshold was 55 %, inside the 51-55 % speed at which two pumps carry normal inflow, so the lag pump could run indefinitely. It was raised to 60 %. One pump then needs at most about 85 % to carry the same flow, which leaves margin before the lag start threshold.

## 6. Pump protection (FB_Pump, per pump)
**Permissives (pump available):** suction valve open (ZSO-101x), no latched trip, no dry-run interlock.

| Trip (latched until RESET) | Condition | Delay |
|---|---|---|
| Motor / VFD fault | VFD fault input | none |
| Overcurrent | motor current > 100 A | 1 s |
| Fail to start | run commanded, no run feedback | 5 s |
| Low discharge flow | running, speed ≥ 60 %, FT-101 < 150 m³/h | 10 s |

RESET clears a trip only if its cause has cleared (a VFD fault must be reset at the drive first). After a trip in MANUAL, the operator must restart the pump deliberately.

## 7. Process interlocks
| ID | Initiator | Action | Reset |
|---|---|---|---|
| I-1 | LALL-101: level < 0.5 m | Stop P-101A and P-101B (dry-run protection) | Automatic when level > 0.6 m; restart blocked meanwhile |
| I-2 | LAHH-101: level > 3.6 m | Close XV-100 (divert inflow to emergency pond); start all available pumps at 100 % | Latched: operator RESET with level below LAH (3.1 m) |

Both interlocks are suppressed while LT-101 is bad, to avoid acting on a failed signal. In a real plant, I-1 and I-2 would be backed by an independent safety instrumented system (separate level switches, IEC 61511). Here they are basic process control system (BPCS) functions.

## 8. Alarms
Twelve alarms, rationalized per ISA-18.2: see [Alarm_Rationalization.md](Alarm_Rationalization.md). Each has an on-delay and a deadband; an alarm that clears before acknowledgement remains as "return to normal, unacknowledged" until the operator acknowledges it.

## 9. Operator interface
ISA-101 high-performance style: grey background, equipment shown dark when running and light when stopped, colour used only for alarms (HIGH red, MEDIUM orange, LOW yellow). Faceplates show pump state, duty, speed, current, run hours and trip reason, and LIC-101 SP / Kp / Ti / PV / OUT. A 10-minute trend shows level, SP and both pump speeds.

## 10. Key parameters (GVL_PAR)
| Parameter | Value | Purpose |
|---|---|---|
| rLAHH / rLAH / rLAL / rLALL | 3.6 / 3.2 / 0.8 / 0.5 m | Level alarm and interlock limits |
| rLevelDB | 0.1 m | Alarm deadband |
| rLeadStart / rLeadStop | 1.5 / 0.9 m | Lead pump start and stop |
| rLagStartSpeed / rLagStopSpeed | 95 / 60 % | Lag pump start and stop |
| tLagStartDelay / tLagStopDelay | 20 / 30 s | Lag start and stop confirmation |
| rRotateTime_s | 600 s | Duty rotation |
| rMinSpeed / rStartSpeed | 30 / 60 % | VFD minimum; speed on start |
| rFAL / rCurrentTrip | 150 m³/h / 100 A | Low-flow and overcurrent trips |
| rLevelFilterTime | 3 s | LIC-101 PV filter |
