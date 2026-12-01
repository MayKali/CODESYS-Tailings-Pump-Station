# I/O List: TK-101 Tailings Sump Pump Station

Document TPS-IO-001 Rev B. PLC tags are in `GVL_IO` ([plc/01_GVL_IO.st](../plc/01_GVL_IO.st)). In this project the field side is simulated by `python/plant_sim.py` over OPC UA. The "Signal" column gives the signal a real installation would use.

| # | Instrument / device tag | Description | Type | Signal | Range / states | PLC tag |
|---|---|---|---|---|---|---|
| 1 | LT-101 | TK-101 sump level | AI | 4-20 mA, 2-wire (radar) | 0-4.0 m; < -0.2 m or > 4.2 m = BAD | `AI_LT101_Level` |
| 2 | FT-101 | Discharge header flow | AI | 4-20 mA (mag flowmeter, slurry service) | 0-1500 m³/h | `AI_FT101_Flow` |
| 3 | PT-101 | Discharge header pressure | AI | 4-20 mA | 0-600 kPa(g) | `AI_PT101_Press` |
| 4 | II-101A | P-101A motor current | AI | VFD network / 4-20 mA | 0-200 A | `AI_P101A_Current` |
| 5 | II-101B | P-101B motor current | AI | VFD network / 4-20 mA | 0-200 A | `AI_P101B_Current` |
| 6 | P-101A | Pump A running (VFD run status) | DI | 24 VDC, VFD relay | 1 = running | `DI_P101A_RunFbk` |
| 7 | P-101B | Pump B running | DI | 24 VDC, VFD relay | 1 = running | `DI_P101B_RunFbk` |
| 8 | SC-101A | VFD A fault | DI | 24 VDC, VFD relay (fail-safe NC) | 1 = fault | `DI_P101A_Fault` |
| 9 | SC-101B | VFD B fault | DI | 24 VDC, VFD relay (fail-safe NC) | 1 = fault | `DI_P101B_Fault` |
| 10 | ZSO-101A | HV-101A suction valve open | DI | 24 VDC limit switch | 1 = open | `DI_HV101A_Open` |
| 11 | ZSO-101B | HV-101B suction valve open | DI | 24 VDC limit switch | 1 = open | `DI_HV101B_Open` |
| 12 | ZSC-100 | XV-100 in divert position | DI | 24 VDC limit switch | 1 = diverted | `DI_XV100_Closed` |
| 13 | P-101A | Pump A run command | DO | 24 VDC to VFD start | 1 = run | `DO_P101A_Run` |
| 14 | P-101B | Pump B run command | DO | 24 VDC to VFD start | 1 = run | `DO_P101B_Run` |
| 15 | SC-101A | VFD A speed reference | AO | 4-20 mA | 0-100 % | `AO_P101A_Speed` |
| 16 | SC-101B | VFD B speed reference | AO | 4-20 mA | 0-100 % | `AO_P101B_Speed` |
| 17 | XY-100 | XV-100 divert solenoid | DO | 24 VDC, de-energise to divert in a real design | 1 = divert | `DO_XV100_Close` |

**Totals:** 5 AI, 7 DI, 3 DO, 2 AO.

**Design notes**
* LT-101 uses NAMUR NE43 signal-failure limits (< 3.6 mA or > 21 mA). Here these are represented by the -0.2 m / 4.2 m BAD-signal limits and tested in FAT T8.
* For a production design, XV-100 would fail to the divert position on loss of air or power, so that an overflow is prevented if the controller fails. The simulated DO uses positive logic for clarity.
