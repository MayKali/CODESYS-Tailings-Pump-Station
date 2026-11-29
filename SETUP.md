# Setup steps: TK-101 tailings pump station

Do these in order. If anything fails, paste me the **full message**. In CODESYS, that's the Messages window: right-click → Copy.

## Phase 1: PLC code (about 45 min)

In the CODESYS project tree, right-click **Application**, choose **Add Object**, and create these objects in this order:

| # | File | Object type | Name |
|---|------|-------------|------|
| 1 | `plc/01_GVL_IO.st` | Global Variable List | `GVL_IO` |
| 2 | `plc/02_GVL_HMI.st` | Global Variable List | `GVL_HMI` |
| 3 | `plc/03_GVL_PAR.st` | Global Variable List | `GVL_PAR` |
| 4 | `plc/04_FB_LimitHyst.st` | POU → Function Block, ST | `FB_LimitHyst` |
| 5 | `plc/05_FB_Alarm.st` | POU → Function Block, ST | `FB_Alarm` |
| 6 | `plc/06_FB_PI.st` | POU → Function Block, ST | `FB_PI` |
| 7 | `plc/07_FB_Pump.st` | POU → Function Block, ST | `FB_Pump` |
| 8 | `plc/08_PRG_Sim.st` | POU → Program, ST | `PRG_Sim` |
| 9 | `plc/09_PRG_Main.st` | POU → Program, ST | `PRG_Main` |
| 10 | `plc/10_PLC_PRG.st` | existing `PLC_PRG` | type `PRG_Main();` in the bottom pane |

**How to paste:**
- **GVLs:** delete the template text and paste everything below the comment header, from `{attribute...}` down to `END_VAR`.
- **POUs (function blocks and programs):** each editor has two panes.
  - **Top pane (declaration):** paste the DECLARATION part, from `FUNCTION_BLOCK ...` or `PROGRAM ...` down to the last `END_VAR`.
  - **Bottom pane (implementation):** paste everything under `IMPLEMENTATION`.

**Then:**
1. Check that **MainTask** is set to cyclic, **t#100ms**, and that it calls `PLC_PRG`.
2. Choose **Build → Build** (F11). It should report **0 errors**. Send me any errors you get.

## Phase 1b: run it with the plant model inside the PLC

1. Make sure the soft PLC is running: tray icon → **Start PLC**.
2. Double-click **Device** → **Scan Network** → select your PC → **OK**.
3. Choose **Online → Login** (Alt+F8). If CODESYS asks you to create a device user, do it and **write the username and password down**, because the Python scripts will need them.
4. When asked to download, say **Yes**. Then **Debug → Start** (F5).
5. Open **PRG_Main** while online. Within about 30 s you should see:
   - `rLevel` moving between 1.8 and 2.0 m
   - `fbP101A.iState = 2` (running)
   - `fbLIC101.rOut` around 60–75 %

## Phase 2: OPC UA and the Python plant model

1. Choose **Online → Logout**.
2. Right-click **Application** → **Add Object** → **Symbol Configuration**. Tick **Support OPC UA features** → **Add**.
3. In the Symbol Configuration editor, click **Build**. Then tick **GVL_IO**, **GVL_HMI** and **GVL_PAR**, and set access to **Read/Write**.
4. Log in again, download, and press **Start**.
5. In a terminal, `cd` into the `python` folder and run:
   ```
   pip install -r requirements.txt
   python plant_sim.py
   ```
   If you created a device user, add `--user <name> --password <pw>`.
6. **Expected result:** `Connected, NN tags found`, and in CODESYS `GVL_HMI.xInternalSim` changes to FALSE.

## Phase 3: HMI

Open a second terminal and run:
```
python hmi.py
```
Add `--user/--password` here too if you needed them for the plant model.
