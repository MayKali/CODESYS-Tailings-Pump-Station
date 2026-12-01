"""TK-101 tailings sump pump station - operator HMI (ISA-101 style).

Grey background, low-saturation graphics; colour is reserved for abnormal
conditions and alarm priorities. Talks to the CODESYS soft PLC over OPC UA.

Usage:  python hmi.py [--url opc.tcp://localhost:4840] [--user U --password P]
"""
import argparse
import asyncio
import collections
import csv
import datetime as dt
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from opcua_common import PlcTags, add_connection_args

# ---------------- ISA-101 palette ----------------
BG = "#D4D4D4"
PANEL = "#C8C8C8"
LINE = "#5A5A5A"
TEXT = "#1E1E1E"
DIM = "#707070"
FILL = "#9FA9B5"          # tank contents, muted
RUN = "#3C3C3C"           # running equipment: dark fill
STOP = "#F0F0F0"          # stopped equipment: light fill
PRIO = {1: "#D90000", 2: "#FF8C00", 3: "#E6D200"}   # alarm priorities
PRIO_NAME = {1: "HIGH", 2: "MED", 3: "LOW"}

# Alarm numbers match the PLC (PRG_Main section 8) and the alarm rationalization table
ALARMS = {
    1: ("LAHH-101", "Sump level high-high - inlet diverted", 1),
    2: ("LAH-101", "Sump level high", 2),
    3: ("LAL-101", "Sump level low", 3),
    4: ("LALL-101", "Sump level low-low - pumps stopped", 1),
    5: ("LT-101", "Level transmitter signal failure", 1),
    6: ("FAL-101", "Low discharge flow - possible plugged line", 2),
    7: ("P-101A", "P-101A tripped", 2),
    8: ("P-101B", "P-101B tripped", 2),
    9: ("HV-101A", "P-101A suction valve not open", 3),
    10: ("HV-101B", "P-101B suction valve not open", 3),
    11: ("P-101A/B", "No pump available", 1),
    12: ("XV-100", "Inlet valve failed to close", 1),
}
STATES = {0: "STOPPED", 1: "STARTING", 2: "RUNNING", 3: "STOPPING", 4: "TRIPPED", 5: "NOT AVAIL"}
TRIPS = {0: "", 1: "Motor/VFD fault", 2: "Overcurrent", 3: "Fail to start", 4: "Low discharge flow"}
SIM_FLAGS = [("xSimPlugLine", "Plug discharge line"), ("xSimMotorFaultA", "P-101A VFD fault"),
             ("xSimOverloadA", "P-101A overload"), ("xSimLT101Fail", "LT-101 signal failure"),
             ("xSimHighInflow", "Inflow surge (+450 m3/h)"), ("xSimCloseSuctionB", "Close HV-101B")]


FAT_TESTS = ["T1 Normal control", "T2 Setpoint change", "T3 Lag pump", "T4 Failover",
             "T5 Overcurrent", "T6 Plugged line", "T7 High-high level", "T8 LT-101 failure",
             "T9 Dry-run protection", "T10 Duty rotation", "T11 Alarm handling", "T12 Bumpless transfer"]


class EventLog:
    """Operator action / test marker log: data/events_<session>.csv"""

    def __init__(self):
        d = Path(__file__).resolve().parent.parent / "data"
        d.mkdir(exist_ok=True)
        self.path = d / f"events_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
        self.fh = open(self.path, "w", newline="")
        self.w = csv.writer(self.fh)
        self.w.writerow(["timestamp", "event", "detail"])

    def log(self, event: str, detail: str = "") -> None:
        self.w.writerow([dt.datetime.now().isoformat(timespec="seconds"), event, detail])
        self.fh.flush()


class PlcLink(threading.Thread):
    """Background OPC UA client: polls tags at 4 Hz and sends queued writes."""

    def __init__(self, args):
        super().__init__(daemon=True)
        self.args = args
        self.snapshot = {}
        self.lock = threading.Lock()
        self.cmdq = queue.Queue()
        self.status = "Connecting..."
        self.connected = False

    def write(self, values: dict) -> None:
        self.cmdq.put(values)

    def get(self) -> dict:
        with self.lock:
            return dict(self.snapshot)

    def run(self) -> None:
        asyncio.run(self._main())

    async def _main(self) -> None:
        while True:
            plc = PlcTags(self.args.url, self.args.user, self.args.password)
            try:
                await plc.connect()
                names = [n for n in plc.nodes if n.startswith(("GVL_IO.", "GVL_HMI."))]
                self.status, self.connected = "Connected", True
                while True:
                    while not self.cmdq.empty():
                        await plc.write(self.cmdq.get_nowait())
                    vals = await plc.read(names)
                    with self.lock:
                        self.snapshot = {k.split(".", 1)[1]: v for k, v in vals.items()}
                    await asyncio.sleep(0.25)
            except Exception as exc:  # noqa: BLE001 - show any comms error, then retry
                self.status, self.connected = f"Comms failed: {exc}", False
                try:
                    await plc.disconnect()
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(3)


class Hmi(tk.Tk):
    def __init__(self, link: PlcLink):
        super().__init__()
        self.link = link
        self.events = EventLog()
        self.active_test = None
        self.title("TK-101 Tailings Sump Pump Station")
        self.configure(bg=BG)
        self.trend = collections.deque(maxlen=600)   # 10 min at 1 s
        self.last_trend = 0.0
        self.blink = False
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background="#E6E6E6", fieldbackground="#E6E6E6", rowheight=22)
        self._build()
        self.after(300, self._update)

    # ---------------- layout ----------------
    def _build(self) -> None:
        top = tk.Frame(self, bg=PANEL, height=44)
        top.pack(fill="x")
        tk.Label(top, text="TK-101 TAILINGS SUMP  |  P-101A/B SLURRY PUMPS", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=10, pady=8)
        self.lbl_conn = tk.Label(top, text="", bg=PANEL, fg=DIM, font=("Segoe UI", 9))
        self.lbl_conn.pack(side="right", padx=10)
        for text, tag in (("RESET", "xCmdReset"), ("ACK ALL", "xCmdAck"),
                          ("MANUAL", "xCmdManual"), ("AUTO", "xCmdAuto")):
            tk.Button(top, text=text, width=9, command=lambda t=tag: self.cmd(t)).pack(side="right", padx=3)
        self.lbl_mode = tk.Label(top, text="", bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold"), width=12)
        self.lbl_mode.pack(side="right", padx=10)
        self.lbl_almcount = tk.Label(top, text="", bg=PANEL, fg=TEXT, font=("Segoe UI", 10))
        self.lbl_almcount.pack(side="right", padx=10)

        mid = tk.Frame(self, bg=BG)
        mid.pack(fill="both", expand=True)
        self.cv = tk.Canvas(mid, width=780, height=440, bg=BG, highlightthickness=0)
        self.cv.grid(row=0, column=0, padx=8, pady=6, sticky="nw")
        self._draw_static()

        right = tk.Frame(mid, bg=BG)
        right.grid(row=0, column=1, rowspan=2, sticky="n", padx=6, pady=6)
        self.fp = {}
        for p in ("A", "B"):
            self.fp[p] = self._pump_faceplate(right, p)
        self._lic_faceplate(right)
        self._sim_panel(right)

        bottom = tk.Frame(mid, bg=BG)
        bottom.grid(row=1, column=0, sticky="nw", padx=8)
        cols = ("prio", "tag", "desc", "state")
        self.alm = ttk.Treeview(bottom, columns=cols, show="headings", height=5)
        for c, w, h in zip(cols, (60, 90, 300, 110), ("Priority", "Tag", "Description", "State")):
            self.alm.heading(c, text=h)
            self.alm.column(c, width=w, anchor="w")
        for prio, colour in PRIO.items():
            self.alm.tag_configure(f"p{prio}", background=colour, foreground="black")
            self.alm.tag_configure(f"p{prio}_rtn", background="#E6E6E6", foreground=colour)
        self.alm.grid(row=0, column=0, sticky="nw")
        self.trend_big = tk.Canvas(self, width=1300, height=170, bg="#E6E6E6",
                                   highlightthickness=1, highlightbackground=LINE)
        self.trend_big.pack(padx=8, pady=6, anchor="w")

    def _pump_faceplate(self, parent, p):
        f = tk.LabelFrame(parent, text=f" P-101{p} ", bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"))
        f.pack(fill="x", pady=4)
        labels = {}
        for r, name in enumerate(("State", "Duty", "Speed", "Current", "Run hours", "Trip")):
            tk.Label(f, text=name, bg=PANEL, fg=DIM, width=9, anchor="w").grid(row=r, column=0, sticky="w")
            labels[name] = tk.Label(f, text="-", bg=PANEL, fg=TEXT, width=18, anchor="w",
                                    font=("Consolas", 10))
            labels[name].grid(row=r, column=1, sticky="w")
        tk.Button(f, text="START", width=7, command=lambda: self.cmd(f"xCmdStart{p}")).grid(row=0, column=2, padx=4)
        tk.Button(f, text="STOP", width=7, command=lambda: self.cmd(f"xCmdStop{p}")).grid(row=1, column=2, padx=4)
        ent = tk.Entry(f, width=7)
        ent.grid(row=2, column=2, padx=4)
        tk.Button(f, text="Set man %", width=9,
                  command=lambda: self.set_real(f"rManSpeed{p}", ent, 30, 100)).grid(row=3, column=2, padx=4)
        return labels

    def _lic_faceplate(self, parent):
        f = tk.LabelFrame(parent, text=" LIC-101 Level control ", bg=PANEL, fg=TEXT,
                          font=("Segoe UI", 10, "bold"))
        f.pack(fill="x", pady=4)
        self.lic = {}
        for r, (name, tag, lo, hi) in enumerate((("SP (m)", "rLevelSP", 1.0, 3.0), ("Kp", "rKp", 0.1, 50),
                                                  ("Ti (s)", "rTi", 0, 3600))):
            tk.Label(f, text=name, bg=PANEL, fg=DIM, width=9, anchor="w").grid(row=r, column=0)
            self.lic[tag] = tk.Label(f, text="-", bg=PANEL, fg=TEXT, width=8, font=("Consolas", 10))
            self.lic[tag].grid(row=r, column=1)
            e = tk.Entry(f, width=7)
            e.grid(row=r, column=2)
            tk.Button(f, text="Set", width=4,
                      command=lambda t=tag, e=e, lo=lo, hi=hi: self.set_real(t, e, lo, hi)).grid(row=r, column=3, padx=3)
        tk.Label(f, text="PV / OUT", bg=PANEL, fg=DIM, width=9, anchor="w").grid(row=3, column=0)
        self.lic["pvout"] = tk.Label(f, text="-", bg=PANEL, fg=TEXT, font=("Consolas", 10))
        self.lic["pvout"].grid(row=3, column=1, columnspan=3, sticky="w")

    def _sim_panel(self, parent):
        f = tk.LabelFrame(parent, text=" Simulation - fault injection and FAT ", bg=PANEL, fg=TEXT,
                          font=("Segoe UI", 10, "bold"))
        f.pack(fill="x", pady=4)
        self.sim_vars = {}
        for k, (tag, text) in enumerate(SIM_FLAGS):
            v = tk.IntVar()
            tk.Checkbutton(f, text=text, variable=v, bg=PANEL, anchor="w",
                           command=lambda t=tag, v=v: self.set_fault(t, bool(v.get()))
                           ).grid(row=k // 2, column=k % 2, sticky="w")
            self.sim_vars[tag] = v
        self.lbl_sim = tk.Label(f, text="", bg=PANEL, fg=DIM)
        self.lbl_sim.grid(row=3, column=0, columnspan=2, sticky="w")
        tf = tk.Frame(f, bg=PANEL)
        tf.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 2))
        tk.Label(tf, text="FAT test", bg=PANEL, fg=DIM).pack(side="left")
        self.cb_test = ttk.Combobox(tf, values=FAT_TESTS, width=20, state="readonly")
        self.cb_test.current(0)
        self.cb_test.pack(side="left", padx=3)
        tk.Button(tf, text="START", width=6, command=self.test_start).pack(side="left", padx=1)
        tk.Button(tf, text="END", width=5, command=self.test_end).pack(side="left", padx=1)
        self.lbl_test = tk.Label(f, text="No test running", bg=PANEL, fg=DIM, font=("Segoe UI", 9, "bold"))
        self.lbl_test.grid(row=5, column=0, columnspan=2, sticky="w")

    def _draw_static(self) -> None:
        c = self.cv
        # inlet line and XV-100
        c.create_text(10, 52, text="From extraction plant", anchor="w", fill=DIM, width=85)
        c.create_line(20, 80, 210, 80, fill=LINE, width=3)
        c.create_line(210, 80, 210, 100, fill=LINE, width=3)
        c.create_text(110, 112, text="XV-100", fill=TEXT)
        c.create_line(110, 80, 110, 30, fill=LINE, width=2, dash=(4, 3))
        c.create_text(116, 22, text="Divert to emergency pond", anchor="w", fill=DIM)
        # tank TK-101: y=100 (4 m) .. 400 (0 m), 75 px/m
        c.create_rectangle(200, 100, 330, 400, outline=LINE, width=2)
        c.create_text(265, 418, text="TK-101  Tailings sump", fill=TEXT)
        for lim, name in ((3.6, "HH"), (3.2, "H"), (0.8, "L"), (0.5, "LL")):
            y = self.ly(lim)
            c.create_line(330, y, 342, y, fill=LINE)
            c.create_text(346, y, text=name, anchor="w", fill=DIM, font=("Segoe UI", 8))
        # suction header and pumps
        c.create_line(330, 385, 380, 385, fill=LINE, width=3)
        c.create_line(380, 290, 380, 385, fill=LINE, width=3)
        for y, p in ((290, "A"), (370, "B")):
            c.create_line(380, y, 432, y, fill=LINE, width=3)
            c.create_text(400, y - 12, text=f"HV-101{p}", fill=DIM, font=("Segoe UI", 8))
            c.create_line(488, y, 530, y, fill=LINE, width=3)
        c.create_line(530, 200, 530, 370, fill=LINE, width=3)
        c.create_line(530, 200, 770, 200, fill=LINE, width=3)
        c.create_text(770, 216, text="To tailings pond", anchor="e", fill=DIM)
        for x, name in ((600, "FT-101"), (690, "PT-101")):
            c.create_line(x, 200, x, 170, fill=LINE)
            c.create_oval(x - 18, 134, x + 18, 170, outline=LINE, width=1.5)
            c.create_text(x, 152, text=name, fill=TEXT, font=("Segoe UI", 8))

    @staticmethod
    def ly(level: float) -> float:
        return 400 - max(0.0, min(4.0, level)) * 75

    # ---------------- commands ----------------
    def cmd(self, tag: str) -> None:
        self.link.write({f"GVL_HMI.{tag}": True})
        self.events.log("CMD", tag)

    def set_fault(self, tag: str, on: bool) -> None:
        self.link.write({f"GVL_HMI.{tag}": on})
        self.events.log("FAULT_ON" if on else "FAULT_OFF", tag)

    def test_start(self) -> None:
        selected = self.cb_test.get()
        if self.active_test:
            self.test_end()
        self.active_test = selected
        self.cb_test.set(selected)
        self.events.log("TEST_START", self.active_test)
        self.lbl_test.config(text=f"> {self.active_test.split()[0]} running", fg=PRIO[1])

    def test_end(self) -> None:
        if self.active_test:
            self.events.log("TEST_END", self.active_test)
            self.lbl_test.config(text=f"{self.active_test.split()[0]} done", fg=TEXT)
            self.active_test = None
            idx = self.cb_test.current()
            if idx < len(FAT_TESTS) - 1:
                self.cb_test.current(idx + 1)

    def set_real(self, tag: str, entry: tk.Entry, lo: float, hi: float) -> None:
        try:
            v = float(entry.get())
        except ValueError:
            return
        if lo <= v <= hi:
            self.link.write({f"GVL_HMI.{tag}": v})
            self.events.log("SET", f"{tag}={v}")
            entry.delete(0, "end")

    # ---------------- cyclic update ----------------
    def _update(self) -> None:
        s = self.link.get()
        self.blink = not self.blink
        self.lbl_conn.config(text=self.link.status, fg=DIM if self.link.connected else PRIO[1])
        if s:
            self._update_graphic(s)
            self._update_faceplates(s)
            self._update_alarms(s)
            self._update_trend(s)
        self.after(500, self._update)

    def _alarm_colour(self, s, idx):
        act = s.get("axAlmActive", [False] * 12)[idx - 1]
        unack = s.get("axAlmUnacked", [False] * 12)[idx - 1]
        if act:
            return PRIO[ALARMS[idx][2]] if (not unack or self.blink) else BG
        return None

    def _update_graphic(self, s) -> None:
        c = self.cv
        c.delete("dyn")
        lvl = s.get("AI_LT101_Level", 0.0)
        bad = s.get("axAlmActive", [False] * 12)[4]
        if not bad:
            c.create_rectangle(202, self.ly(lvl), 328, 398, fill=FILL, outline="", tags="dyn")
        sp_y = self.ly(s.get("rLevelSP", 2.0))
        c.create_polygon(188, sp_y - 6, 198, sp_y, 188, sp_y + 6, fill=TEXT, tags="dyn")
        c.create_text(184, sp_y, text="SP", anchor="e", fill=TEXT, font=("Segoe UI", 8), tags="dyn")
        # level readout with alarm border
        border = None
        for idx in (1, 2, 3, 4, 5):
            border = border or self._alarm_colour(s, idx)
        txt = "BAD PV" if bad else f"{lvl:5.2f} m"
        c.create_rectangle(215, 230, 315, 270, fill="#EEEEEE", outline=border or LINE,
                           width=4 if border else 1, tags="dyn")
        c.create_text(265, 243, text="LT-101", fill=DIM, font=("Segoe UI", 8), tags="dyn")
        c.create_text(265, 258, text=txt, fill=TEXT, font=("Consolas", 11, "bold"), tags="dyn")
        # XV-100
        closed = s.get("DI_XV100_Closed", False)
        col = RUN if closed else STOP
        c.create_polygon(98, 70, 98, 90, 110, 80, fill=col, outline=LINE, tags="dyn")
        c.create_polygon(122, 70, 122, 90, 110, 80, fill=col, outline=LINE, tags="dyn")
        if closed:
            c.create_text(110, 128, text="CLOSED - DIVERTING", fill=PRIO[1], font=("Segoe UI", 8, "bold"), tags="dyn")
        # pumps
        for y, p, ai in ((290, "A", 7), (370, "B", 8)):
            run = s.get(f"DI_P101{p}_RunFbk", False)
            state = s.get(f"iState{p}", 0)
            outline = self._alarm_colour(s, ai) or LINE
            c.create_oval(432, y - 28, 488, y + 28, fill=RUN if run else STOP, outline=outline,
                          width=4 if outline != LINE else 2, tags="dyn")
            c.create_text(460, y, text=f"P-101{p}", fill=STOP if run else TEXT,
                          font=("Segoe UI", 8, "bold"), tags="dyn")
            lead = (s.get("iLeadPump", 1) == 1) == (p == "A")
            c.create_text(548, y + 18, anchor="w", fill=TEXT, font=("Consolas", 9), tags="dyn",
                          text=f"{'LEAD' if lead else 'LAG '} {STATES.get(state, '?'):9s} "
                               f"{s.get(f'AO_P101{p}_Speed', 0):5.1f}%  {s.get(f'AI_P101{p}_Current', 0):5.1f} A")
            hv_open = s.get(f"DI_HV101{p}_Open", True)
            c.create_rectangle(394, y - 6, 406, y + 6, fill=STOP if hv_open else PRIO[3], outline=LINE, tags="dyn")
        # instruments
        flow_col = self._alarm_colour(s, 6)
        c.create_text(600, 112, text=f"{s.get('AI_FT101_Flow', 0):6.0f} m3/h", fill=TEXT,
                      font=("Consolas", 10, "bold"), tags="dyn")
        if flow_col:
            c.create_oval(580, 132, 620, 172, outline=flow_col, width=4, tags="dyn")
        c.create_text(690, 112, text=f"{s.get('AI_PT101_Press', 0):6.0f} kPa", fill=TEXT,
                      font=("Consolas", 10, "bold"), tags="dyn")
        if s.get("xDryRunIlk"):
            c.create_text(560, 420, text="DRY-RUN INTERLOCK ACTIVE", fill=PRIO[1],
                          font=("Segoe UI", 9, "bold"), tags="dyn")

    def _update_faceplates(self, s) -> None:
        auto = s.get("xAutoMode", True)
        self.lbl_mode.config(text="AUTO" if auto else "MANUAL", bg=PANEL if auto else PRIO[3])
        self.lbl_almcount.config(text=f"Alarms: {s.get('iAlmCountActive', 0)} active, "
                                      f"{s.get('iAlmCountUnacked', 0)} unacked")
        for p in ("A", "B"):
            lb = self.fp[p]
            state = s.get(f"iState{p}", 0)
            lead = (s.get("iLeadPump", 1) == 1) == (p == "A")
            lb["State"].config(text=STATES.get(state, "?"), fg=PRIO[1] if state == 4 else TEXT)
            lb["Duty"].config(text="LEAD" if lead else "LAG")
            lb["Speed"].config(text=f"{s.get(f'AO_P101{p}_Speed', 0):5.1f} %  (man {s.get(f'rManSpeed{p}', 0):.0f})")
            lb["Current"].config(text=f"{s.get(f'AI_P101{p}_Current', 0):5.1f} A")
            lb["Run hours"].config(text=f"{s.get(f'rRunHours{p}', 0):8.3f} h")
            lb["Trip"].config(text=TRIPS.get(s.get(f"iTrip{p}", 0), "?"), fg=PRIO[1])
        for tag in ("rLevelSP", "rKp", "rTi"):
            self.lic[tag].config(text=f"{s.get(tag, 0):.2f}")
        self.lic["pvout"].config(text=f"{s.get('AI_LT101_Level', 0):.2f} m / {s.get('rPidOut', 0):.1f} %")
        for tag, v in self.sim_vars.items():
            v.set(1 if s.get(tag) else 0)
        self.lbl_sim.config(text="Plant model: " + ("PLC internal (PRG_Sim)" if s.get("xInternalSim")
                                                    else "Python plant_sim.py"))

    def _update_alarms(self, s) -> None:
        act = s.get("axAlmActive", [False] * 12)
        unack = s.get("axAlmUnacked", [False] * 12)
        self.alm.delete(*self.alm.get_children())
        rows = []
        for idx, (tag, desc, prio) in ALARMS.items():
            a, u = act[idx - 1], unack[idx - 1]
            if not (a or u):
                continue
            state = "ACTIVE UNACK" if a and u else "ACTIVE" if a else "RTN UNACK"
            rows.append((prio, not a, idx, tag, desc, state))
        for prio, rtn, idx, tag, desc, state in sorted(rows):
            self.alm.insert("", "end", values=(PRIO_NAME[prio], tag, desc, state),
                            tags=(f"p{prio}_rtn" if rtn else f"p{prio}",))

    def _update_trend(self, s) -> None:
        now = time.monotonic()
        if now - self.last_trend >= 1.0:
            self.last_trend = now
            self.trend.append((s.get("AI_LT101_Level", 0.0), s.get("rLevelSP", 2.0),
                               s.get("AO_P101A_Speed", 0.0), s.get("AO_P101B_Speed", 0.0)))
        t = self.trend_big
        t.delete("all")
        w, h = 1300, 170
        x0, x1 = 60, w - 60          # plot area left/right
        y0, y1 = 26, h - 26          # plot area top/bottom
        lscale = (y1 - y0) / 4.0     # px per metre (0-4 m)
        sscale = (y1 - y0) / 100.0   # px per % (0-100 %)
        span = 600                   # seconds shown

        # title and legend
        t.create_text(x0, 11, anchor="w", fill=TEXT, font=("Segoe UI", 9, "bold"),
                      text="LT-101 level and pump speed - last 10 min")
        legend = [("Level (m)", "#1F3F73", 2, None), ("SP (m)", TEXT, 1, (6, 3)),
                  ("P-101A speed (%)", "#8A8A8A", 1, None), ("P-101B speed (%)", "#B0B0B0", 1, (2, 2))]
        lx = x0 + 330
        for name, col, wid, dash in legend:
            t.create_line(lx, 11, lx + 26, 11, fill=col, width=wid, dash=dash)
            t.create_text(lx + 32, 11, anchor="w", text=name, fill=TEXT, font=("Segoe UI", 8))
            lx += 150

        # axes and grid
        t.create_rectangle(x0, y0, x1, y1, outline=LINE)
        for lvl in range(5):
            y = y1 - lvl * lscale
            t.create_line(x0, y, x1, y, fill="#CCCCCC")
            t.create_text(x0 - 6, y, text=f"{lvl}", anchor="e", fill=DIM, font=("Segoe UI", 8))
            t.create_text(x1 + 6, y, text=f"{lvl * 25}", anchor="w", fill=DIM, font=("Segoe UI", 8))
        t.create_text(x0 - 40, (y0 + y1) / 2, text="m", fill=DIM, font=("Segoe UI", 8))
        t.create_text(x1 + 40, (y0 + y1) / 2, text="%", fill=DIM, font=("Segoe UI", 8))
        dx = (x1 - x0) / (span - 1)
        for m in range(0, 11):          # x-axis ticks every minute
            x = x0 + (span - 1 - m * 60) * dx
            t.create_line(x, y1, x, y1 + 4, fill=LINE)
            if m % 2 == 0:
                t.create_line(x, y0, x, y1, fill="#DDDDDD")
            t.create_text(x, y1 + 13, text="now" if m == 0 else f"-{m} min", fill=DIM, font=("Segoe UI", 8))

        n = len(self.trend)
        if n < 2:
            return

        def pts(i, scale):
            out = []
            for k, row in enumerate(self.trend):
                v = max(0.0, min(4.0 if scale == lscale else 100.0, row[i]))
                out += [x0 + (span - n + k) * dx, y1 - v * scale]
            return out
        t.create_line(*pts(2, sscale), fill="#8A8A8A", width=1)
        t.create_line(*pts(3, sscale), fill="#B0B0B0", width=1, dash=(2, 2))
        t.create_line(*pts(1, lscale), fill=TEXT, width=1, dash=(6, 3))
        t.create_line(*pts(0, lscale), fill="#1F3F73", width=2)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_connection_args(parser)
    args = parser.parse_args()
    link = PlcLink(args)
    link.start()
    Hmi(link).mainloop()


if __name__ == "__main__":
    main()
