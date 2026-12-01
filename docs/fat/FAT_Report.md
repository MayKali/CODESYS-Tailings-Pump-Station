# TK-101 Pump Station - Automated FAT Report

- **Run:** 2026-12-01 11:08 to 11:33 (24 min)
- **Logic version:** git `5b91009`, PLC logic rev 3 (verified at start)
- **Setup:** CODESYS Control Win V3 soft PLC, Python plant model over OPC UA (software-in-the-loop)
- **Method:** `python/run_fat.py` injects each fault over OPC UA, checks the PLC response against its acceptance criterion, and logs every action to `data/` (events + 1 s historian).
- **Result:** **12 / 12 tests passed**

| Test | Result | Duration | Checks |
|---|---|---|---|
| T1 Normal control | ✅ PASS | 2.0 min | 4/4 |
| T2 Setpoint change | ✅ PASS | 3.4 min | 4/4 |
| T3 Lag pump | ✅ PASS | 2.7 min | 4/4 |
| T4 Failover | ✅ PASS | 0.5 min | 5/5 |
| T5 Overcurrent | ✅ PASS | 0.1 min | 3/3 |
| T6 Plugged line | ✅ PASS | 0.4 min | 5/5 |
| T7 High-high level | ✅ PASS | 2.1 min | 9/9 |
| T8 LT-101 failure | ✅ PASS | 0.3 min | 4/4 |
| T9 Dry-run protection | ✅ PASS | 5.1 min | 5/5 |
| T10 Duty rotation | ✅ PASS | 2.1 min | 3/3 |
| T11 Alarm handling | ✅ PASS | 0.1 min | 5/5 |
| T12 Bumpless transfer | ✅ PASS | 0.2 min | 2/2 |

![Session overview](overview.png)

## Key figures from the historian

| Test | Start | Duration | Level min (m) | Level max (m) | Max speed A / B (%) | Max alarms active | Trips seen | XV-100 diverted |
|---|---|---|---|---|---|---|---|---|
| T1 Normal control | 11:08:50 | 2m01s | 1.98 | 2.04 | 0 / 76 | 0 | - | no |
| T2 Setpoint change | 11:10:53 | 3m26s | 1.99 | 2.53 | 100 / 100 | 0 | - | no |
| T3 Lag pump | 11:15:07 | 2m40s | 1.89 | 2.39 | 100 / 100 | 0 | - | no |
| T4 Failover | 11:17:49 | 0m29s | 1.91 | 2.00 | 60 / 69 | 1 | Motor/VFD fault | no |
| T5 Overcurrent | 11:18:21 | 0m05s | 2.01 | 2.05 | 60 / 69 | 1 | Overcurrent | no |
| T6 Plugged line | 11:18:29 | 0m24s | 2.06 | 2.32 | 75 / 74 | 2 | Low discharge flow | no |
| T7 High-high level | 11:21:03 | 2m06s | 2.14 | 3.60 | 100 / 100 | 5 | Motor/VFD fault | yes |
| T8 LT-101 failure | 11:24:31 | 0m20s | -0.50 | 2.12 | 60 / 0 | 1 | - | no |
| T9 Dry-run protection | 11:24:53 | 5m09s | 0.50 | 2.13 | 100 / 0 | 2 | - | no |
| T10 Duty rotation | 11:31:00 | 2m04s | 1.86 | 2.04 | 78 / 78 | 0 | - | no |
| T11 Alarm handling | 11:33:06 | 0m08s | -0.50 | 2.07 | 64 / 0 | 1 | - | no |
| T12 Bumpless transfer | 11:33:16 | 0m14s | 2.07 | 2.11 | 67 / 0 | 0 | - | no |

## T1 Normal control - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Level within ±0.10 m of SP (last 60 s) | max deviation 0.017 m | ≤ 0.10 m | PASS |
| Lead pump P-101B running throughout |  |  | PASS |
| Lead speed steady 50-85 % | 71.9-74.6 % | 50-85 % | PASS |
| No alarms active |  |  | PASS |

![T1 trend](T1_trend.png)

<details><summary>HMI screenshot</summary>

![T1 HMI](T1_hmi.png)

</details>

## T2 Setpoint change - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Level reaches new SP 2.5 m | 74 s to 2.45 m | ≤ 300 s | PASS |
| Overshoot < 0.15 m | peak 2.528 m | < 2.65 m | PASS |
| Settled within ±0.10 m | 2.520 m |  | PASS |
| Level returns to SP 2.0 m | 41 s |  | PASS |

![T2 trend](T2_trend.png)

<details><summary>HMI screenshot</summary>

![T2 HMI](T2_hmi.png)

</details>

## T3 Lag pump - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Lag pump P-101A starts on high demand | 72 s after surge |  | PASS |
| Lead at ≥ 95 % when lag started | lead 100 % |  | PASS |
| Lag pump stops when demand falls | 68 s after surge removed |  | PASS |
| Lead P-101B keeps running |  |  | PASS |

![T3 trend](T3_trend.png)

<details><summary>HMI screenshot</summary>

![T3 HMI](T3_hmi.png)

</details>

## T4 Failover - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| P-101A trips on VFD fault | Motor/VFD fault | Motor/VFD fault | PASS |
| P-101B takes over as lead | running 1.5 s after trip | ≤ 5 s | PASS |
| Alarm 7 'P-101A tripped' active and unacknowledged |  |  | PASS |
| Level held within ±0.3 m of SP during failover | max dev 0.05 m |  | PASS |
| P-101A trip resets after fault cleared | 2.0 s |  | PASS |

![T4 trend](T4_trend.png)

<details><summary>HMI screenshot</summary>

![T4 HMI](T4_hmi.png)

</details>

## T5 Overcurrent - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| P-101A trips on overcurrent | Overcurrent | Overcurrent | PASS |
| Trip within 3 s of overload | 1.5 s | ≤ 3 s (1 s delay) | PASS |
| Standby P-101B takes over |  |  | PASS |

![T5 trend](T5_trend.png)

<details><summary>HMI screenshot</summary>

![T5 HMI](T5_hmi.png)

</details>

## T6 Plugged line - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| FAL-101 low discharge flow alarm | 5.6 s, flow 42 m³/h | < 150 m³/h | PASS |
| P-101B trips on low discharge flow | Low discharge flow |  | PASS |
| Standby P-101A starts and also trips (common line plugged) | Low discharge flow |  | PASS |
| Alarm 11 'No pump available' active |  |  | PASS |
| Control recovers after line cleared and reset | 0.5 s |  | PASS |

![T6 trend](T6_trend.png)

<details><summary>HMI screenshot</summary>

![T6 HMI](T6_hmi.png)

</details>

## T7 High-high level - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| No pump available alarm (P-101A tripped, HV-101B closed) |  |  | PASS |
| LAH-101 at 3.2 m | level 3.25 m |  | PASS |
| LAHH-101 closes XV-100 (inflow diverted) | level 3.60 m |  | PASS |
| Level stops rising once diverted | 3.60 -> 3.60 m |  | PASS |
| Both pumps run at 100 % while I-2 is active | A 100 % / B 100 % |  | PASS |
| XV-100 stays latched closed below LAH until reset | level 2.85 m |  | PASS |
| RESET reopens XV-100 when level below LAH |  |  | PASS |
| LIC-101 output ≥ 90 % while level > SP + 0.5 m after reset | min output 100.0 % over 30 samples | ≥ 90 % | PASS |
| Level falling towards SP after reset | 2.83 -> 2.57 m |  | PASS |

![T7 trend](T7_trend.png)

<details><summary>HMI screenshot</summary>

![T7 HMI](T7_hmi.png)

</details>

## T8 LT-101 failure - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| LT-101 signal failure alarm | 1.5 s |  | PASS |
| LIC-101 output frozen on bad PV | drift 0.00 % | < 0.5 % | PASS |
| Lead P-101A keeps running (no spurious stop) |  |  | PASS |
| Level alarms suppressed while PV bad |  |  | PASS |

![T8 trend](T8_trend.png)

<details><summary>HMI screenshot</summary>

![T8 HMI](T8_hmi.png)

</details>

## T9 Dry-run protection - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| LAL-101 alarm at 0.8 m | level 0.79 m |  | PASS |
| LALL-101 dry-run interlock at 0.5 m | level 0.51 m |  | PASS |
| P-101A stopped by interlock | 0.0 s |  | PASS |
| Restart blocked while interlock active |  |  | PASS |
| Lead restarts in AUTO above 1.5 m | level 1.51 m |  | PASS |

![T9 trend](T9_trend.png)

<details><summary>HMI screenshot</summary>

![T9 HMI](T9_hmi.png)

</details>

## T10 Duty rotation - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Lead rotates when run time exceeds setting | P-101A -> P-101B |  | PASS |
| Rotation interval matches 120 s setting | 122 s | 110-140 s | PASS |
| Only the new lead runs after rotation | lead P-101A |  | PASS |

![T10 trend](T10_trend.png)

<details><summary>HMI screenshot</summary>

![T10 HMI](T10_hmi.png)

</details>

## T11 Alarm handling - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| New alarm: ACTIVE + UNACKED |  |  | PASS |
| After ACK: ACTIVE, acknowledged |  |  | PASS |
| After clearing: alarm gone |  |  | PASS |
| Cleared before ACK: RTN UNACK (not active, unacked) |  |  | PASS |
| ACK clears RTN UNACK |  |  | PASS |

![T11 trend](T11_trend.png)

<details><summary>HMI screenshot</summary>

![T11 HMI](T11_hmi.png)

</details>

## T12 Bumpless transfer - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| AUTO -> MANUAL: no speed bump | max change 0.00 % | < 2 % | PASS |
| MANUAL -> AUTO: no speed bump (PID preloaded) | mean change 0.50 % (sample noise ±0.5 %) | < 1 % mean | PASS |

![T12 trend](T12_trend.png)

<details><summary>HMI screenshot</summary>

![T12 HMI](T12_hmi.png)

</details>
