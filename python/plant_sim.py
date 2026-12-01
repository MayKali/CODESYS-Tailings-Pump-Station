"""TK-101 tailings sump plant model + historian.

Runs the process model in Python and exchanges I/O with the CODESYS soft PLC
over OPC UA at 10 Hz (a software-in-the-loop "digital twin"):

    PLC outputs (run commands, VFD speeds, XV-100)  -->  model
    model  -->  PLC inputs (level, flow, pressure, currents, feedbacks)

Fault injection flags are read from GVL_HMI.xSim..., so the HMI controls them.
Every second a row is appended to data/history_<date>.csv.

Usage:  python plant_sim.py [--url opc.tcp://localhost:4840] [--user U --password P]
"""
import argparse
import asyncio
import csv
import datetime as dt
import logging
import math
import random
import time
from pathlib import Path

from opcua_common import PlcTags, add_connection_args

# ---------------- Process constants (same as PRG_Sim) ----------------
AREA = 12.0           # m2 sump cross-section
QMAX = 720.0          # m3/h per pump at 100 % speed
NOFLOW_SPEED = 25.0   # % speed to overcome static head
INFLOW_NOM = 430.0    # m3/h
START_DELAY = 1.5     # s VFD ramp before run feedback
CYCLE = 0.1           # s

OUT_TAGS = ["GVL_IO.DO_P101A_Run", "GVL_IO.DO_P101B_Run", "GVL_IO.AO_P101A_Speed",
            "GVL_IO.AO_P101B_Speed", "GVL_IO.DO_XV100_Close"]
FAULT_TAGS = ["GVL_HMI.xSimPlugLine", "GVL_HMI.xSimMotorFaultA", "GVL_HMI.xSimOverloadA",
              "GVL_HMI.xSimLT101Fail", "GVL_HMI.xSimHighInflow", "GVL_HMI.xSimCloseSuctionB"]
LOG_TAGS = ["GVL_HMI.rLevelSP", "GVL_HMI.rPidOut", "GVL_HMI.iLeadPump", "GVL_HMI.iStateA",
            "GVL_HMI.iStateB", "GVL_HMI.iTripA", "GVL_HMI.iTripB", "GVL_HMI.iAlmCountActive",
            "GVL_HMI.iAlmCountUnacked", "GVL_HMI.xAutoMode", "GVL_HMI.xDryRunIlk"]


class SumpModel:
    """Mass balance for the sump plus simple pump, motor and instrument models."""

    def __init__(self, level: float = 1.8):
        self.level = level
        self.t = 0.0
        self.run_timer = {"A": 0.0, "B": 0.0}
        self.inflow = 0.0
        self.qout = 0.0
        self.drift = 0.0

    def step(self, out: dict, f: dict, dt_s: float) -> dict:
        self.t += dt_s
        # Inflow: nominal + slow swing + random walk; diverted when XV-100 closed
        self.drift = max(-40.0, min(40.0, self.drift + random.gauss(0, 0.5)))
        self.inflow = INFLOW_NOM + 60.0 * math.sin(self.t / 120.0) + self.drift
        if f["xSimHighInflow"]:
            self.inflow += 450.0
        if out["DO_XV100_Close"]:
            self.inflow = 0.0

        fault_a = f["xSimMotorFaultA"]
        suction_b = not f["xSimCloseSuctionB"]
        run = {}
        for p, fault in (("A", fault_a), ("B", False)):
            if out[f"DO_P101{p}_Run"] and not fault:
                self.run_timer[p] += dt_s
            else:
                self.run_timer[p] = 0.0
            run[p] = self.run_timer[p] >= START_DELAY

        def pump_q(p, ok=True):
            s = out[f"AO_P101{p}_Speed"]
            frac = min(1.0, max(0.0, (s - NOFLOW_SPEED) / (100.0 - NOFLOW_SPEED)))
            return QMAX * frac if (run[p] and ok) else 0.0

        q = pump_q("A") + pump_q("B", suction_b)
        if run["A"] and run["B"]:
            q *= 0.85
        if f["xSimPlugLine"]:
            q *= 0.1
        self.qout = q

        self.level += (self.inflow - q) / 3600.0 * dt_s / AREA
        self.level = min(4.0, max(0.0, self.level))

        sa = out["AO_P101A_Speed"] / 100.0
        sb = out["AO_P101B_Speed"] / 100.0
        cur_a = (15.0 + 75.0 * sa ** 3) * (0.7 if f["xSimPlugLine"] else 1.0) if run["A"] else 0.0
        cur_b = (15.0 + 75.0 * sb ** 3) * (0.7 if f["xSimPlugLine"] else 1.0) if run["B"] else 0.0
        if f["xSimOverloadA"] and run["A"]:
            cur_a += 90.0
        if run["A"] or run["B"]:
            press = 80.0 + 320.0 * max(sa, sb) ** 2
            if f["xSimPlugLine"]:
                press *= 1.4
        else:
            press = 0.0

        noise = random.gauss
        level_meas = -0.5 if f["xSimLT101Fail"] else self.level + noise(0, 0.004)
        return {
            "GVL_IO.AI_LT101_Level": level_meas,
            "GVL_IO.AI_FT101_Flow": max(0.0, q * (1 + noise(0, 0.01))),
            "GVL_IO.AI_PT101_Press": max(0.0, press + (noise(0, 2.0) if press else 0.0)),
            "GVL_IO.AI_P101A_Current": max(0.0, cur_a + (noise(0, 0.5) if cur_a else 0.0)),
            "GVL_IO.AI_P101B_Current": max(0.0, cur_b + (noise(0, 0.5) if cur_b else 0.0)),
            "GVL_IO.DI_P101A_RunFbk": run["A"],
            "GVL_IO.DI_P101B_RunFbk": run["B"],
            "GVL_IO.DI_P101A_Fault": fault_a,
            "GVL_IO.DI_P101B_Fault": False,
            "GVL_IO.DI_HV101A_Open": True,
            "GVL_IO.DI_HV101B_Open": suction_b,
            "GVL_IO.DI_XV100_Closed": bool(out["DO_XV100_Close"]),
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_connection_args(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)   # hide per-cycle library chatter

    plc = PlcTags(args.url, args.user, args.password)
    await plc.connect()
    await plc.write({"GVL_HMI.xInternalSim": False})   # take over from PRG_Sim
    logging.info("Python plant model running. Ctrl+C to stop (PLC falls back to PRG_Sim).")

    data_dir = Path(__file__).resolve().parent.parent / "data"
    data_dir.mkdir(exist_ok=True)
    csv_path = data_dir / f"history_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"   # one file per session
    new_file = True
    fh = open(csv_path, "w", newline="")
    logging.info("Historian: %s", csv_path)
    writer = csv.writer(fh)
    fault_cols = [t.split(".")[1] for t in FAULT_TAGS]
    header = (["timestamp", "level_m", "level_meas_m", "level_sp_m", "inflow_m3h", "flow_m3h",
               "press_kpa", "speed_a", "speed_b", "current_a", "current_b", "run_a", "run_b",
               "pid_out", "lead", "state_a", "state_b", "trip_a", "trip_b", "alarms_active",
               "alarms_unacked", "auto", "xv100_closed", "dry_run_ilk"] + fault_cols)
    if new_file:
        writer.writerow(header)

    model = SumpModel()
    last_log = 0.0
    last = time.monotonic()
    try:
        while True:
            t0 = time.monotonic()
            dt_s = min(0.5, t0 - last)
            last = t0
            vals = await plc.read(OUT_TAGS + FAULT_TAGS + LOG_TAGS)
            out = {k.split(".")[1]: v for k, v in vals.items() if k in OUT_TAGS}
            faults = {k.split(".")[1]: bool(v) for k, v in vals.items() if k in FAULT_TAGS}
            inputs = model.step(out, faults, dt_s)
            await plc.write(inputs)

            if t0 - last_log >= 1.0:
                last_log = t0
                g = lambda tag, d=0: vals.get(f"GVL_HMI.{tag}", d)   # noqa: E731
                writer.writerow([
                    dt.datetime.now().isoformat(timespec="seconds"),
                    round(model.level, 3), round(inputs["GVL_IO.AI_LT101_Level"], 3),
                    g("rLevelSP"), round(model.inflow, 1), round(model.qout, 1),
                    round(inputs["GVL_IO.AI_PT101_Press"], 1),
                    round(out["AO_P101A_Speed"], 1), round(out["AO_P101B_Speed"], 1),
                    round(inputs["GVL_IO.AI_P101A_Current"], 1), round(inputs["GVL_IO.AI_P101B_Current"], 1),
                    int(inputs["GVL_IO.DI_P101A_RunFbk"]), int(inputs["GVL_IO.DI_P101B_RunFbk"]),
                    round(g("rPidOut", 0.0), 1), g("iLeadPump"), g("iStateA"), g("iStateB"),
                    g("iTripA"), g("iTripB"), g("iAlmCountActive"), g("iAlmCountUnacked"),
                    int(bool(g("xAutoMode"))), int(bool(out["DO_XV100_Close"])),
                    int(bool(g("xDryRunIlk")))] + [int(faults[c]) for c in fault_cols])
                fh.flush()
            await asyncio.sleep(max(0.0, CYCLE - (time.monotonic() - t0)))
    finally:
        fh.close()
        try:
            await plc.write({"GVL_HMI.xInternalSim": True})
        finally:
            await plc.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
