# TK-101 Pump Station - Automated FAT Report

- **Run:** 2026-12-01 08:16 to 08:44 (28 min)
- **Logic version (git):** `ac62048`
- **Setup:** CODESYS Control Win V3 soft PLC, Python plant model over OPC UA (software-in-the-loop)
- **Method:** `python/run_fat.py` injects each fault over OPC UA, checks the PLC response against its acceptance criterion, and logs every action to `data/` (events + 1 s historian).
- **Result:** **12 / 12 tests passed**

| Test | Result | Duration | Checks |
|---|---|---|---|
| T1 Normal control | ✅ PASS | 2.0 min | 4/4 |
| T2 Setpoint change | ✅ PASS | 3.2 min | 4/4 |
| T3 Lag pump | ✅ PASS | 2.7 min | 4/4 |
| T4 Failover | ✅ PASS | 0.4 min | 5/5 |
| T5 Overcurrent | ✅ PASS | 0.1 min | 3/3 |
| T6 Plugged line | ✅ PASS | 0.4 min | 5/5 |
| T7 High-high level | ✅ PASS | 2.0 min | 6/6 |
| T8 LT-101 failure | ✅ PASS | 0.3 min | 4/4 |
| T9 Dry-run protection | ✅ PASS | 5.6 min | 5/5 |
| T10 Duty rotation | ✅ PASS | 2.1 min | 3/3 |
| T11 Alarm handling | ✅ PASS | 0.1 min | 5/5 |
| T12 Bumpless transfer | ✅ PASS | 0.2 min | 2/2 |

![Session overview](overview.png)

## Key figures from the historian

| Test | Start | Duration | Level min (m) | Level max (m) | Max speed A / B (%) | Max alarms active | Trips seen | XV-100 diverted |
|---|---|---|---|---|---|---|---|---|
| T1 Normal control | 08:16:50 | 2m00s | 1.85 | 2.02 | 73 / 0 | 0 | - | no |
| T2 Setpoint change | 08:18:53 | 3m11s | 2.02 | 2.58 | 100 / 100 | 0 | - | no |
| T3 Lag pump | 08:22:57 | 2m44s | 1.84 | 2.37 | 100 / 100 | 0 | - | no |
| T4 Failover | 08:25:44 | 0m25s | 1.86 | 1.90 | 0 / 61 | 1 | Motor/VFD fault | no |
| T5 Overcurrent | 08:26:12 | 0m04s | 1.90 | 1.92 | 60 / 60 | 1 | Overcurrent | no |
| T6 Plugged line | 08:26:19 | 0m24s | 1.94 | 2.13 | 71 / 69 | 3 | Low discharge flow | no |
| T7 High-high level | 08:26:46 | 1m58s | 2.14 | 3.61 | 100 / 100 | 5 | Motor/VFD fault | yes |
| T8 LT-101 failure | 08:33:02 | 0m20s | -0.50 | 2.19 | 66 / 0 | 1 | - | no |
| T9 Dry-run protection | 08:34:38 | 5m39s | 0.50 | 2.15 | 100 / 0 | 2 | - | no |
| T10 Duty rotation | 08:42:20 | 2m03s | 1.85 | 2.02 | 60 / 76 | 0 | - | no |
| T11 Alarm handling | 08:44:26 | 0m07s | -0.50 | 2.07 | 64 / 0 | 1 | - | no |
| T12 Bumpless transfer | 08:44:36 | 0m13s | 2.07 | 2.11 | 67 / 0 | 0 | - | no |

## T1 Normal control - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Level within ±0.10 m of SP (last 60 s) | max deviation 0.030 m | ≤ 0.10 m | PASS |
| Lead pump P-101A running throughout |  |  | PASS |
| Lead speed steady 50-85 % | 67.7-73.2 % | 50-85 % | PASS |
| No alarms active |  |  | PASS |

![T1 trend](T1_trend.png)

<details><summary>HMI screenshot</summary>

![T1 HMI](T1_hmi.png)

</details>

## T2 Setpoint change - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Level reaches new SP 2.5 m | 54 s to 2.45 m | ≤ 300 s | PASS |
| Overshoot < 0.15 m | peak 2.573 m | < 2.65 m | PASS |
| Settled within ±0.10 m | 2.560 m |  | PASS |
| Level returns to SP 2.0 m | 47 s |  | PASS |

![T2 trend](T2_trend.png)

<details><summary>HMI screenshot</summary>

![T2 HMI](T2_hmi.png)

</details>

## T3 Lag pump - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| Lag pump P-101B starts on high demand | 84 s after surge |  | PASS |
| Lead at ≥ 95 % when lag started | lead 100 % |  | PASS |
| Lag pump stops when demand falls | 59 s after surge removed |  | PASS |
| Lead P-101A keeps running |  |  | PASS |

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
| Level held within ±0.3 m of SP during failover | max dev 0.13 m |  | PASS |
| P-101A trip resets after fault cleared |  |  | PASS |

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
| FAL-101 low discharge flow alarm | 5.1 s, flow 38 m³/h | < 150 m³/h | PASS |
| P-101B trips on low discharge flow | Low discharge flow |  | PASS |
| Standby P-101A starts and also trips (common line plugged) | Low discharge flow |  | PASS |
| Alarm 11 'No pump available' active |  |  | PASS |
| Control recovers after line cleared and reset | 1.5 s |  | PASS |

![T6 trend](T6_trend.png)

<details><summary>HMI screenshot</summary>

![T6 HMI](T6_hmi.png)

</details>

## T7 High-high level - PASS

| Check | Measured | Criterion | Result |
|---|---|---|---|
| No pump available alarm (P-101A tripped, HV-101B closed) |  |  | PASS |
| LAH-101 at 3.2 m | level 3.23 m |  | PASS |
| LAHH-101 closes XV-100 (inflow diverted) | level 3.60 m |  | PASS |
| Level stops rising once diverted | 3.60 -> 3.60 m |  | PASS |
| XV-100 stays latched closed below LAH until reset | level 2.85 m |  | PASS |
| RESET reopens XV-100 when level below LAH |  |  | PASS |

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
| LAL-101 alarm at 0.8 m | level 0.78 m |  | PASS |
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
| MANUAL -> AUTO: no speed bump (PID preloaded) | mean change 0.48 % (sample noise ±0.6 %) | < 1 % mean | PASS |

![T12 trend](T12_trend.png)

<details><summary>HMI screenshot</summary>

![T12 HMI](T12_hmi.png)

</details>
