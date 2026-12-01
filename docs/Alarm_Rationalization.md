# Alarm Rationalization: TK-101 Tailings Sump Pump Station

Document TPS-ALM-001 Rev B, following the ISA-18.2 alarm management lifecycle. Each alarm has a defined consequence, an operator action and the time available to act. Alarms without an operator action were not configured.

**Priority basis**
* **HIGH:** environmental release or equipment damage likely within minutes; act immediately.
* **MEDIUM:** a process upset is developing, or redundancy is lost; act within about 5 minutes.
* **LOW:** abnormal condition with no immediate consequence; act when able.

| # | Tag | Description | Setpoint | Deadband | On-delay | Priority | Consequence if ignored | Operator action | Time to respond |
|---|---|---|---|---|---|---|---|---|---|
| 1 | LAHH-101 | Sump level high-high, inlet diverted | > 3.6 m | 0.1 m | 1 s | HIGH | Overflow imminent; I-2 has diverted feed to the emergency pond (pond capacity is limited) | Confirm XV-100 diverted and pumps at 100 %; find and fix the cause (trips, plugged line); RESET below 3.1 m | < 5 min |
| 2 | LAH-101 | Sump level high | > 3.2 m | 0.1 m | 2 s | MED | High-high and diversion in about 1-3 min | Check both pumps available and running; start standby; ask the extraction plant to reduce feed | < 2 min |
| 3 | LAL-101 | Sump level low | < 0.8 m | 0.1 m | 2 s | LOW | Approaching pump dry-run limit | Check feed from the extraction plant; verify LT-101 against the local gauge | < 10 min |
| 4 | LALL-101 | Sump level low-low, pumps stopped | < 0.5 m | 0.1 m | 1 s | HIGH | Pumps stopped by I-1; pump seal and impeller damage if bypassed | Do not override; find why level is low (feed loss, LT-101 error); pumps restart in AUTO above 1.5 m | < 5 min |
| 5 | LT-101 | Level transmitter signal failure | < -0.2 or > 4.2 m | n/a | 1 s | HIGH | No level control or level protection: overflow or dry run possible | Switch to MANUAL, run on the local gauge, call instrumentation | < 2 min |
| 6 | FAL-101 | Low discharge flow, possible plugged line | < 150 m³/h, pump ≥ 60 % | 20 m³/h | 5 s | MED | Running pump trips in 5 s more; sump fills | Check PT-101 (high = plug) and the valve lineup; prepare to flush the line | < 1 min |
| 7 | P-101A | P-101A tripped | trip latched | n/a | 0 s | MED | Redundancy lost (standby has taken over) | Read the trip reason on the faceplate, inspect, reset | < 15 min |
| 8 | P-101B | P-101B tripped | trip latched | n/a | 0 s | MED | Redundancy lost | As 7 | < 15 min |
| 9 | HV-101A | P-101A suction valve not open | ZSO-101A = 0 | n/a | 2 s | LOW | Pump A unavailable | Open the valve, or confirm intentional isolation for maintenance | < 30 min |
| 10 | HV-101B | P-101B suction valve not open | ZSO-101B = 0 | n/a | 2 s | LOW | Pump B unavailable | As 9 | < 30 min |
| 11 | P-101A/B | No pump available | both unavailable | n/a | 1 s | HIGH | Sump fills to overflow in about 3-4 min | Restore a pump immediately (reset, open valve); be ready to divert | < 2 min |
| 12 | XV-100 | Inlet valve failed to divert | cmd ≠ ZSC-100 | n/a | 5 s | HIGH | Diversion failed at high-high: overflow | Divert manually at the valve or stop the upstream feed; call maintenance | Immediate |

**Priority distribution:** HIGH 5 / MEDIUM 4 / LOW 3. This is higher in HIGH than the ISA-18.2 guide (about 5 % / 15 % / 80 %) because the alarm set is small and focused on protection; a full plant alarm list would be dominated by LOW alarms.

**Suppression:** alarms 1-4 are suppressed while LT-101 is BAD (alarm 5 covers it). Alarm 6 is armed only when a pump is running at ≥ 60 % speed, to avoid nuisance alarms at minimum speed.

**Verified by:** FAT T4-T9 and T11 ([report](fat/FAT_Report.md)).
