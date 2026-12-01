# Tailings Sump Pump Station: learning PLC control without any hardware

This is a project done in CODESYS simulating oil-sands tailings sump with two slurry pumps, an operator screen, and a test script that throws faults at it to see if the control logic holds up.

This README is mostly about what I learned building it, including the parts that didn't work the first time.

![HMI during a test where both pumps are out and the sump hits high-high level](docs/fat/T7_hmi.png)
*The operator screen during one of the tests: one pump tripped, the other's suction valve closed, the level at high-high, and the inlet diverting to the emergency pond.*

## What it does
Tailings slurry flows into a 4 m sump at about 430 m³/h. Two pumps on variable speed drives send it to the tailings pond. The sump is small, so with no pump running it overflows in roughly 3-4 minutes. The PLC has to:

* keep the level at 2 m by adjusting pump speed (a PI loop);
* run one pump as lead and start the second if one can't keep up, or if the lead fails;
* trip a pump on motor fault, overcurrent, failure to start, or a plugged discharge line;
* stop the pumps before the sump runs dry, and divert the inflow before it overflows;
* raise alarms with priorities, so the operator knows what matters first.

## How it's built
| Part | What I used |
|---|---|
| PLC logic | CODESYS V3.5 SP22, Structured Text (IEC 61131-3), running on the free CODESYS Control Win soft PLC |
| "The plant" | A Python model of the sump, pumps and instruments (`python/plant_sim.py`), talking to the PLC over OPC UA |
| Operator screen | Python/Tkinter HMI in an ISA-101 style: grey screens, colour only for alarms (`python/hmi.py`) |
| Testing | A Python script that runs 12 acceptance tests automatically and writes a report with graphs (`python/run_fat.py`) |

![How the pieces connect](docs/architecture.svg)

See also: a simplified [P&ID](docs/PID_TK101.svg), a [description of how the control works](docs/Control_Narrative.md), an [I/O list](docs/IO_List.md), a [cause and effect table](docs/Cause_and_Effect.md) and an [alarm list](docs/Alarm_Rationalization.md).

## What I learned

### 1. Getting two programs to talk is half the work
The control logic built fine. Getting Python to connect to the PLC's OPC UA server took longer than writing it:
* The server rejected my login (`BadIdentityTokenInvalid`) because it had no certificate and wouldn't accept a plain-text password. For a local test I enabled anonymous access; on a real network you'd set up certificates.
* Then Python connected but saw none of my variables, because the Symbol Configuration hadn't been downloaded to the PLC. I wrote a small script (`python/browse_tree.py`) that prints everything the server exposes, and that showed what was missing.

### 4. Tests find problems you didn't think to look for
Clicking through tests by hand was slow and easy to get wrong, so I scripted them. The script injects a fault, waits, and checks the response against a pass/fail rule. Running it found three real problems in my control logic:

* **The second pump never switched off.** I'd set it to stop below 55 % speed, but two pumps sharing normal flow sit at about 51-55 %, so sometimes they never dropped below it. I moved the threshold to 60 % and made it a setting.
* **The pump speed was jittery.** Noise on the level reading went straight through the controller and made the speed command jump about ±2 %. On real equipment that's wear for no reason, so I added a 3-second filter on the level signal.
* **The one I'm most glad I caught.** All 12 tests passed, but when I looked at the logged data from the overflow test, the controller had slowed the pumps to minimum *while the sump was still 0.85 m above target*. The cause: while both pumps were out, the controller's integral term wound up to about -115 %, and when a pump came back it was pulling the wrong way. The fix was to clamp the integral to the output range. I added a check to that test so it can't come back unnoticed.

![Before the fix: output drops to 30 % while the level is still near 3 m](docs/findings/F3_before_T7_trend.png)

The big lesson: **a passing test only proves what the test checks.** Looking at the actual data is what caught the worst bug.

### 5. The test script needed testing too
The second full run failed two tests:
* My script cleared a simulated fault and pressed RESET in the same instant. The PLC correctly ignored the reset because the fault hadn't cleared yet, which is what a real PLC should do. Now the script keeps pressing RESET until the trip clears.
* I'd changed the code but hadn't downloaded it to the PLC, so I tested old logic for 25 minutes. Now the PLC reports a logic version number

### 6. Small details matter more than I expected
* A reset that undoes itself is dangerous. The overflow protection stays latched until an operator resets it and the level is safe.
* A broken level transmitter reads below 4 mA. My logic treats that as a bad signal: it freezes the pump speed and suppresses the level alarms, instead of reacting to a fake "empty tank".

## Results
The final run passed **12 / 12 tests** ([full report with graphs for every test](docs/fat/FAT_Report.md)). They cover normal control, setpoint changes, the second pump starting and stopping, pump trips and failover, a plugged line, the overflow scenario, a failed transmitter, dry-run protection, duty rotation, alarm acknowledgement and switching between auto and manual.

![T7 overflow test after the fix](docs/fat/T7_trend.png)

## What I'd do next
* Rewrite the pump trips in **ladder logic**, and port the logic to **Allen-Bradley**.
* Build the operator screen in **Ignition**, which is more like what's used on site than my Python HMI.

## Running it yourself
You need Windows, CODESYS V3.5 SP22 (free) and Python 3.10+. Step-by-step instructions are in [SETUP.md](SETUP.md).
```
pip install -r python/requirements.txt
python python/plant_sim.py
python python/hmi.py
python python/run_fat.py --screenshots
```

