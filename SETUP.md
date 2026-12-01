# Setup

Tested on Windows 11 with CODESYS V3.5 SP22 and Python 3.12-3.15.

## 1. Install
* **CODESYS V3.5 SP22.** It includes CODESYS Control Win V3, the soft PLC. Without a licence the runtime stops after about 2 hours; restart it from the tray icon.
* **Python 3.10 or later**, then:
  ```
  pip install -r python/requirements.txt
  ```

## 2. Build the PLC project
1. In CODESYS, create a new **Standard project**: device **CODESYS Control Win V3 x64**, PLC_PRG in **Structured Text**. Alternatively, open `Tailings Pump Station.project` in the repo root.
2. **Tools → Scripting → Execute Script File** → `tools/create_codesys_objects.py`. This creates or updates every GVL and POU from `plc/*.st`, sets PLC_PRG to call `PRG_Main()`, sets MainTask to 100 ms, and builds the project. It should report 0 errors.
3. Add the OPC UA symbols: right-click **Application → Add Object → Symbol Configuration**, tick **Support OPC UA features**, click **Build**, then tick `GVL_IO`, `GVL_HMI` and `GVL_PAR` with read/write access.

## 3. Run the soft PLC
1. Tray icon **CODESYS Control Win V3 x64 → Start PLC**.
2. **Device → Scan Network**, select your PC. **Online → Login** (create a device user if asked), download, then **F5**. The status bar must show **RUN**.
3. Allow anonymous OPC UA access for this local demo: **Device → Communication Settings → Device ▾ → Change Runtime Security Policy → Allow anonymous login**. Then restart the PLC and press F5 again.
   *For anything beyond a local demo, use user authentication with a server certificate instead.*

## 4. Run the system (Windows Terminal, three panes)
```
cd python
python plant_sim.py              # pane 1: takes over from PRG_Sim, logs data/history_*.csv
python hmi.py                    # pane 2: operator HMI
python run_fat.py --screenshots  # pane 3: automated FAT, writes docs/fat/
```
Options: `--tests T3,T7` runs selected tests only; `--url`, `--user` and `--password` set the OPC UA connection.

## Troubleshooting
| Symptom | Fix |
|---|---|
| HMI shows pumps stopped, LIC-101 OUT 0 %, no alarms | The PLC is in STOP after a download: press F5 |
| `BadIdentityTokenInvalid` | Allow anonymous login (step 3.3), or pass `--user/--password` with a certified endpoint |
| `Could not find GVL_IO / GVL_HMI` | Symbol Configuration missing or not downloaded; `python/browse_tree.py` lists what the server exposes |
| Values freeze after about 2 h | Demo runtime expired: Start PLC, Login, F5 |
