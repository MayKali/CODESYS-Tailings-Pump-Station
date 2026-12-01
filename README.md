# TK-101 Tailings Sump Pump Station: PLC control, commissioned in software-in-the-loop

PLC control system for an oil-sands tailings sump with two duty/standby VFD slurry pumps. It covers level control, lead/lag sequencing, pump protection, overflow diversion and ISA-18.2 alarms. It was written in **IEC 61131-3 Structured Text on a CODESYS soft PLC**, connected over **OPC UA** to a Python process model, and verified by a **12-test automated factory acceptance test (FAT)** that injects faults and checks every response.

**FAT result: 12 / 12 tests pass** ([report](docs/fat/FAT_Report.md)). Running the suite and reviewing its historian data found **three control-design defects**, all fixed and re-tested ([findings](#what-testing-found)).

![HMI during the plugged-discharge-line test](docs/fat/T6_hmi.png)

## The problem
Tailings slurry from the extraction plant drains into a 4 m sump (TK-101) at about 430 m³/h, and two 720 m³/h slurry pumps send it to the tailings pond. With no pump running, the sump goes from setpoint to overflow in about 3-4 minutes. An overflow is a reportable environmental release; a pump that runs dry destroys its seals. The controller has to keep the level steady, use both pumps sensibly, ride through pump failures, and divert the feed before the sump overflows.

| | |
|---|---|
| [P&ID](docs/PID_TK101.svg) | ISA-5.1 symbols, interlocks I-1 / I-2 |
| [Control narrative](docs/Control_Narrative.md) | Modes, LIC-101, lead/lag, protection, parameters |
| [I/O list](docs/IO_List.md) | 17 points: 5 AI, 7 DI, 3 DO, 2 AO |
| [Cause & effect matrix](docs/Cause_and_Effect.md) | 16 causes against pumps, XV-100, LIC-101 and alarms |
| [Alarm rationalization](docs/Alarm_Rationalization.md) | 12 alarms with consequence, operator action and response time (ISA-18.2) |
| [FAT procedure](docs/FAT_Procedure.md) and [FAT report](docs/fat/FAT_Report.md) | Test specification, punch list, automated results |

![P&ID](docs/PID_TK101.svg)

## Architecture
![Architecture](docs/architecture.svg)

The PLC runs the same logic it would run on a real controller. Only the field (sump, pumps, instruments) is simulated, so control behaviour, alarms and trips can be tested before anything touches equipment.

## Control functions
* **LIC-101 level control:** PI on a filtered level PV driving the VFD speed. It has anti-windup, integrator clamping, bumpless AUTO/MANUAL transfer, and holds its output on a failed transmitter.
* **Lead/lag:** the lag pump starts on sustained high demand and stops when one pump can cope. If the lead pump fails, the lag takes over within one scan. Duty rotates on lead run time.
* **Pump protection (`FB_Pump`):** suction-valve permissive, plus latched trips on VFD fault, overcurrent, fail-to-start and low discharge flow (plugged line).
* **Interlocks:** I-1 stops the pumps on low-low level (dry run). I-2 diverts the feed to the emergency pond and runs all pumps at full speed on high-high level, and stays latched until an operator resets it.
* **Alarms (`FB_Alarm`):** on-delays, deadbands, priorities, and acknowledged / unacknowledged / return-to-normal states.

## Automated FAT
`python/run_fat.py` acts as the commissioning engineer. It drives the live system over OPC UA, injects each fault, presses the HMI buttons, and checks each response against an acceptance criterion. It logs every action and generates a report with a historian trend per test.

| Test | What is proven |
|---|---|
| T1-T2 | Steady control (±0.03 m) and setpoint tracking |
| T3 | Lag pump starts on a surge and stops after it |
| T4-T5 | VFD fault and overcurrent trips; standby takes over in 1.5 s |
| T6 | Plugged line: low-flow alarm, trip of both pumps, "no pump available" alarm |
| T7 | Overflow scenario: high-high, inflow diverted, latch held until reset, controller recovers |
| T8 | Transmitter failure: output frozen, no spurious stop, alarms suppressed |
| T9 | Dry-run interlock stops the pump and blocks a restart |
| T10-T12 | Duty rotation timing, alarm acknowledge states, bumpless transfer |

![T7 trend](docs/fat/T7_trend.png)

## What testing found
| # | Found by | Defect | Fix |
|---|---|---|---|
| F1 | Dry run of the test suite | Lag-stop threshold (55 %) sat inside the two-pump operating point (51-55 %), so the lag pump never stopped | Threshold raised to 60 % and made a parameter |
| F2 | Dry run of the test suite | Transmitter noise multiplied by controller gain gave ±2 % VFD speed jitter | 3 s first-order PV filter |
| F3 | Historian review of FAT run 1, where **all tests had passed** | After the overflow event the controller drove the pumps to **minimum speed with the level 0.85 m above setpoint**: the bumpless-transfer preload had wound the integral to -115 % | Integral clamped to the output range; a T7 check added so it cannot regress |

The test harness was tested too. FAT run 2 exposed a race in the runner (RESET sent before the simulated fault had cleared, which the PLC correctly ignored) and a stale PLC download. The runner now retries the reset, and it refuses to start unless the PLC is in RUN on the expected logic revision (`GVL_PAR.iLogicRev`).

F3 shows why the data was reviewed even after a full pass:

![F3 before fix](docs/findings/F3_before_T7_trend.png)

## Run it
Requirements: Windows, CODESYS V3.5 SP22 with CODESYS Control Win V3 (free), Python 3.10+. Full steps are in [SETUP.md](SETUP.md).
```
pip install -r python/requirements.txt
python python/plant_sim.py              # process model + historian
python python/hmi.py                    # operator HMI
python python/run_fat.py --screenshots  # automated FAT, about 30 min
```

## Repository layout
```
plc/      IEC 61131-3 source (GVLs, FB_Pump, FB_PI, FB_Alarm, PRG_Main, PRG_Sim) and the CODESYS project
tools/    CODESYS scripting-engine script that builds the project from plc/*.st
python/   plant model, HMI, OPC UA helpers, FAT runner, report plots
docs/     P&ID, narrative, I/O list, C&E, alarm rationalization, FAT procedure, findings
docs/fat/ generated FAT report, trends and HMI screenshots
data/     historian and event logs from the FAT runs
```

## Standards applied
IEC 61131-3 (PLC languages) · ISA-5.1 (instrument symbols and tags) · ISA-18.2 (alarm management) · ISA-101 (HMI design) · NAMUR NE43 (4-20 mA signal-failure limits)

## Next steps
* Port the pump logic to Allen-Bradley (Connected Components Workbench, Micro800), and write the permissives and trips in ladder logic.
* Build the operator HMI in Ignition SCADA over the same OPC UA connection.
* Compare PID with MPC on the level loop.

---
*Mohamad Abbas, EIT. Process and plant are simulated for portfolio purposes.*
