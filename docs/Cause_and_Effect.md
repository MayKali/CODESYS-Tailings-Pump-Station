# Cause and effect table

What each abnormal condition makes the PLC do, and which test checks it.

**Key:** **T** = trip, latched until RESET. **S** = stop or inhibit, clears automatically. **X** = action. **F** = freeze. **A#** = alarm number ([alarm rationalization](Alarm_Rationalization.md)). **L** = latched until operator RESET.

| # | Cause (initiator) | Delay | P-101A | P-101B | Lag pump start | All pumps 100 % | XV-100 divert | LIC-101 | Alarm | FAT test |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | LT-101 > 3.6 m (LAHH) | 0 s | | | X | X | X (L) | overridden | A1 | T7 |
| C2 | LT-101 > 3.2 m (LAH) | 2 s | | | | | | | A2 | T7 |
| C3 | LT-101 < 0.8 m (LAL) | 2 s | | | | | | | A3 | T9 |
| C4 | LT-101 < 0.5 m (LALL) | 0 s | S | S | | | | | A4 | T9 |
| C5 | LT-101 signal BAD | 0 s | hold | hold | | | | F | A5 (A1-A4 suppressed) | T8 |
| C6 | SC-101A VFD fault | 0 s | T | start as lead | | | | | A7 | T4 |
| C7 | II-101A > 100 A | 1 s | T | start as lead | | | | | A7 | T5 |
| C8 | P-101A run cmd, no feedback | 5 s | T | start as lead | | | | | A7 | (logic) |
| C9 | FT-101 < 150 m³/h, pump ≥ 60 % | 5 s / 10 s | T (if running) | T (if running) | | | | | A6, A7/A8 | T6 |
| C10 | ZSO-101A = 0 (HV-101A not open) | 2 s | S (not available) | start as lead | | | | | A9 | (logic) |
| C11 | ZSO-101B = 0 (HV-101B not open) | 2 s | start as lead | S (not available) | | | | | A10 | T7 |
| C12 | P-101A and P-101B both unavailable | 1 s | | | | | | | A11 | T6, T7 |
| C13 | XV-100 commanded, ZSC-100 not made | 5 s | | | | | | | A12 | (logic) |
| C14 | LIC-101 ≥ 95 % and level > SP + 0.3 m | 20 s | | | X | | | | | T3 |
| C15 | LIC-101 < 60 % (lag running) | 30 s | | | stop lag | | | | | T3 |
| C16 | Lead run time ≥ rotation time | n/a | swap | swap | | | | | | T10 |

**Notes**
1. P-101B trips (motor fault, overcurrent, fail to start) mirror C6-C8, with P-101A taking over.
2. "Start as lead" means the failover in the lead/lag sequence: the available pump becomes lead within one scan and runs after its 1.5 s VFD ramp (measured 1.5 s in FAT T4).
3. C9: FAL-101 alarms after 5 s; the running pump trips after 10 s. With a common discharge, the standby also trips after it starts, and A11 follows.
4. RESET of XV-100 (C1) is accepted only with level below LAH − deadband (3.1 m).
