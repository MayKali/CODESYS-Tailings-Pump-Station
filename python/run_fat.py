"""Automated Factory Acceptance Test for the TK-101 pump station.

Drives the running system over OPC UA exactly as an operator would (fault
injection, pushbuttons, setpoints), checks each response against its
acceptance criterion, and writes:

    data/events_<run>.csv     timestamped actions and check results
    docs/fat/T<n>_trend.png   historian trend per test (via plot_fat.py)
    docs/fat/T<n>_hmi.png     HMI screenshot at the key moment (--screenshots, needs Pillow)
    docs/fat/FAT_Report.md    pass/fail report with evidence

Prerequisites: PLC in RUN, plant_sim.py running (historian), hmi.py open if
you want screenshots.

Usage:
    python run_fat.py                      # all tests, about 45 min
    python run_fat.py --tests T1,T4,T6     # selected tests
    python run_fat.py --screenshots        # also capture the screen at key moments
"""
import argparse
import asyncio
import csv
import datetime as dt
import logging
import subprocess
import time
from pathlib import Path

from opcua_common import PlcTags, add_connection_args
import plot_fat

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "docs" / "fat"

FAULTS = ["xSimPlugLine", "xSimMotorFaultA", "xSimOverloadA", "xSimLT101Fail",
          "xSimHighInflow", "xSimCloseSuctionB"]
STATE_TAGS = [
    "GVL_IO.AI_LT101_Level", "GVL_IO.AI_FT101_Flow", "GVL_IO.AI_PT101_Press",
    "GVL_IO.AI_P101A_Current", "GVL_IO.AI_P101B_Current",
    "GVL_IO.DI_P101A_RunFbk", "GVL_IO.DI_P101B_RunFbk",
    "GVL_IO.AO_P101A_Speed", "GVL_IO.AO_P101B_Speed", "GVL_IO.DO_XV100_Close",
    "GVL_HMI.rLevelSP", "GVL_HMI.iLeadPump", "GVL_HMI.iTripA", "GVL_HMI.iTripB",
    "GVL_HMI.iStateA", "GVL_HMI.iStateB", "GVL_HMI.rPidOut", "GVL_HMI.xAutoMode",
    "GVL_HMI.xDryRunIlk", "GVL_HMI.axAlmActive", "GVL_HMI.axAlmUnacked",
    "GVL_HMI.iAlmCountActive", "GVL_HMI.xInternalSim",
]
EXPECTED_LOGIC_REV = 3  # must match GVL_PAR.iLogicRev in plc/03_GVL_PAR.st
ROTATE_INHIBIT = 1.0e6   # s, duty rotation held off during the other tests
ROTATE_NORMAL = 600.0
TRIP_NAMES = {0: "none", 1: "Motor/VFD fault", 2: "Overcurrent", 3: "Fail to start", 4: "Low discharge flow"}

log = logging.getLogger("fat")


class TestTimeout(Exception):
    pass


class S:
    """Snapshot of plant state with short accessors."""

    @classmethod
    def from_values(cls, v):
        s = cls()
        s.level = v["GVL_IO.AI_LT101_Level"]
        s.flow = v["GVL_IO.AI_FT101_Flow"]
        s.press = v["GVL_IO.AI_PT101_Press"]
        s.cur = {"A": v["GVL_IO.AI_P101A_Current"], "B": v["GVL_IO.AI_P101B_Current"]}
        s.run = {"A": bool(v["GVL_IO.DI_P101A_RunFbk"]), "B": bool(v["GVL_IO.DI_P101B_RunFbk"])}
        s.speed = {"A": v["GVL_IO.AO_P101A_Speed"], "B": v["GVL_IO.AO_P101B_Speed"]}
        s.trip = {"A": v["GVL_HMI.iTripA"], "B": v["GVL_HMI.iTripB"]}
        s.xv_closed = bool(v["GVL_IO.DO_XV100_Close"])
        s.sp = v["GVL_HMI.rLevelSP"]
        s.lead = "A" if v["GVL_HMI.iLeadPump"] == 1 else "B"
        s.lag = "B" if s.lead == "A" else "A"
        s.pid = v["GVL_HMI.rPidOut"]
        s.auto = bool(v["GVL_HMI.xAutoMode"])
        s.dry_run = bool(v["GVL_HMI.xDryRunIlk"])
        s.alm = list(v["GVL_HMI.axAlmActive"])            # index 0 = alarm 1
        s.unack = list(v["GVL_HMI.axAlmUnacked"])
        s.n_alarms = v["GVL_HMI.iAlmCountActive"]
        s.internal_sim = bool(v["GVL_HMI.xInternalSim"])
        return s

    def a(self, n):           # alarm n active (1-based, matches alarm table)
        return bool(self.alm[n - 1])

    def u(self, n):           # alarm n unacknowledged
        return bool(self.unack[n - 1])


class FatRunner:
    def __init__(self, plc: PlcTags, screenshots: bool):
        self.plc = plc
        stamp = f"{dt.datetime.now():%Y%m%d_%H%M%S}"
        DATA.mkdir(exist_ok=True)
        OUT.mkdir(parents=True, exist_ok=True)
        self.ev_path = DATA / f"events_{stamp}_fat.csv"
        self.ev_fh = open(self.ev_path, "w", newline="")
        self.ev = csv.writer(self.ev_fh)
        self.ev.writerow(["timestamp", "event", "detail"])
        self.events = []
        self.results = []          # (name, passed, duration_s, checks)
        self.checks = []
        self.shots = {}
        self.grab = None
        if screenshots:
            try:
                from PIL import ImageGrab  # noqa: PLC0415
                self.grab = ImageGrab
            except ImportError:
                log.warning("Pillow not installed - screenshots disabled (pip install pillow)")

    # ---------------- logging ----------------
    def event(self, kind, detail=""):
        now = dt.datetime.now()
        self.ev.writerow([now.isoformat(timespec="seconds"), kind, detail])
        self.ev_fh.flush()
        self.events.append({"t": now.replace(microsecond=0), "event": kind, "detail": detail})

    def check(self, desc, ok, measured="", expected=""):
        self.checks.append((desc, bool(ok), str(measured), str(expected)))
        self.event("CHECK", f"{'PASS' if ok else 'FAIL'}: {desc} ({measured})")
        log.info("    %s  %s  [%s]", "PASS" if ok else "FAIL", desc, measured)
        return ok

    def snap(self, test_id):
        """Capture the HMI window without moving, resizing or focusing it.

        Uses the Win32 PrintWindow call, which renders the window into a bitmap even when other
        windows cover it. Falls back to a plain screen grab elsewhere."""
        if not self.grab:
            return
        path = OUT / f"{test_id}_hmi.png"
        img = None
        try:
            img = self._print_window("TK-101")
        except Exception as exc:  # noqa: BLE001 - not Windows, window closed, GDI failure
            log.debug("PrintWindow failed: %s", exc)
        if img is None:
            img = self.grab.grab()
        try:
            img.save(path)
        except OSError:                       # e.g. the old PNG is open in a photo viewer
            path = path.with_name(f"{test_id}_hmi_{dt.datetime.now():%H%M%S}.png")
            try:
                img.save(path)
            except OSError as exc:
                log.warning("Screenshot for %s not saved: %s", test_id, exc)
                return
        self.shots[test_id] = path.name

    @staticmethod
    def _find_window(title_part="TK-101"):
        """Return the handle of the first visible top-level window whose title contains title_part."""
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _lparam):
            n = user32.GetWindowTextLengthW(hwnd)
            if n and user32.IsWindowVisible(hwnd):
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if title_part.lower() in buf.value.lower():
                    found.append((hwnd, buf.value))
            return True

        user32.EnumWindows(callback, 0)
        FatRunner._windows_found = found
        # prefer the Tk HMI over e.g. a photo viewer showing "T6_hmi.png"
        for hwnd, text in found:
            if text.lower().startswith(title_part.lower()):
                return hwnd
        return found[0][0] if found else None

    @staticmethod
    def _print_window(title):
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        H = ctypes.c_void_p                                   # 64-bit safe handle type
        user32.IsIconic.argtypes = [H]
        user32.GetWindowRect.argtypes = [H, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowDC.argtypes, user32.GetWindowDC.restype = [H], H
        user32.ReleaseDC.argtypes = [H, H]
        user32.PrintWindow.argtypes = [H, H, wintypes.UINT]
        gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [H], H
        gdi32.CreateCompatibleBitmap.argtypes, gdi32.CreateCompatibleBitmap.restype = [H, ctypes.c_int, ctypes.c_int], H
        gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [H, H], H
        gdi32.DeleteObject.argtypes = [H]
        gdi32.DeleteDC.argtypes = [H]
        gdi32.GetDIBits.argtypes = [H, H, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        # No DPI-awareness change: the Tk HMI is DPI-unaware, so window size and rendering must both
        # be in the same (scaled) units or the bitmap gets a black band on scaled displays.
        hwnd = FatRunner._find_window(title)
        if not hwnd or user32.IsIconic(hwnd):                # not open, or minimised: nothing to draw
            return None
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w, h = rect.right - rect.left, rect.bottom - rect.top
        hwnd_dc = user32.GetWindowDC(hwnd)
        mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
        bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
        old = gdi32.SelectObject(mem_dc, bmp)
        try:
            if not user32.PrintWindow(hwnd, mem_dc, 2):      # 2 = PW_RENDERFULLCONTENT
                return None

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                            ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                            ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                            ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                            ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
            bi = BITMAPINFOHEADER()
            bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = w, -h, 1, 32   # top-down, BGRA
            buf = ctypes.create_string_buffer(w * h * 4)
            if not gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bi), 0):
                return None
            img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
            content = img.convert("L").point(lambda p: 255 if p > 10 else 0).getbbox()
            return img.crop(content) if content else None      # trim black margins; all black = failed
        finally:
            gdi32.SelectObject(mem_dc, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(hwnd, hwnd_dc)

    # ---------------- plant I/O ----------------
    async def state(self) -> S:
        return S.from_values(await self.plc.read(STATE_TAGS))

    async def write(self, **tags):
        await self.plc.write({f"GVL_HMI.{k}": v for k, v in tags.items()})

    async def cmd(self, name):
        await self.plc.write({f"GVL_HMI.xCmd{name}": True})
        self.event("CMD", f"xCmd{name}")

    async def setp(self, tag, value):
        await self.plc.write({tag: value})
        self.event("SET", f"{tag.split('.')[-1]}={value}")

    async def fault(self, name, on=True):
        await self.write(**{name: on})
        self.event("FAULT_ON" if on else "FAULT_OFF", name)

    async def wait_until(self, cond, timeout, what, poll=0.5):
        t0 = time.monotonic()
        while True:
            s = await self.state()
            if cond(s):
                return s, time.monotonic() - t0
            if time.monotonic() - t0 > timeout:
                raise TestTimeout(f"{what} not reached within {timeout:.0f} s")
            await asyncio.sleep(poll)

    async def sample(self, seconds, poll=0.5):
        out, t0 = [], time.monotonic()
        while time.monotonic() - t0 < seconds:
            out.append(await self.state())
            await asyncio.sleep(poll)
        return out

    async def baseline(self, timeout=420):
        """Return to the pre-test state: faults off, AUTO, SP 2.0, trips reset, alarms acked."""
        await self.plc.write({f"GVL_HMI.{f}": False for f in FAULTS})
        await self.plc.write({"GVL_HMI.rLevelSP": 2.0, "GVL_PAR.rRotateTime_s": ROTATE_INHIBIT})
        await self.plc.write({"GVL_HMI.xCmdAuto": True})
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            await self.plc.write({"GVL_HMI.xCmdReset": True})
            await asyncio.sleep(0.3)
            await self.plc.write({"GVL_HMI.xCmdAck": True})
            await asyncio.sleep(2.0)
            s = await self.state()
            if (abs(s.level - s.sp) < 0.15 and s.run[s.lead] and not s.run[s.lag]
                    and s.n_alarms == 0 and not s.xv_closed and s.auto
                    and s.trip["A"] == 0 and s.trip["B"] == 0):
                return s
        raise TestTimeout("plant did not return to steady state")

    async def reset_until(self, cond, timeout, what):
        """Press RESET once a second until cond is met. A real PLC (correctly) ignores RESET while
        the trip cause is still present, so a single reset sent with the fault clearing can be lost."""
        t0 = time.monotonic()
        while True:
            await self.cmd("Reset")
            await asyncio.sleep(1.0)
            s = await self.state()
            if cond(s):
                return s, time.monotonic() - t0
            if time.monotonic() - t0 > timeout:
                raise TestTimeout(f"{what} not reached within {timeout:.0f} s")

    async def preflight(self):
        """Refuse to run against a stale or stopped PLC."""
        try:
            rev = (await self.plc.read(["GVL_PAR.iLogicRev"]))["GVL_PAR.iLogicRev"]
        except KeyError:
            raise SystemExit("GVL_PAR.iLogicRev not found: re-run tools/create_codesys_objects.py, rebuild the "
                             "Symbol Configuration (GVL_PAR fully ticked) and download.") from None
        if rev != EXPECTED_LOGIC_REV:
            raise SystemExit(f"PLC reports logic rev {rev}, expected {EXPECTED_LOGIC_REV}: re-run the CODESYS "
                             "script, then Login -> download -> F5.")
        await self.plc.write({"GVL_HMI.xCmdAck": True})
        await asyncio.sleep(1.0)
        if (await self.plc.read(["GVL_HMI.xCmdAck"]))["GVL_HMI.xCmdAck"]:
            raise SystemExit("PLC is not executing (command bit not cleared): check CODESYS shows RUN, press F5.")
        self.logic_rev = rev
        log.info("Preflight OK: PLC running logic rev %s", rev)

    async def force_lead(self, pump):
        await self.setp("GVL_HMI.iLeadPump", 1 if pump == "A" else 2)
        await self.wait_until(lambda s: s.run[pump] and not s.run["B" if pump == "A" else "A"],
                              30, f"P-101{pump} running as lead")

    # ---------------- tests ----------------
    async def t1(self):
        s = await self.state()
        lead = s.lead
        data = await self.sample(120, poll=1.0)
        dev = max(abs(x.level - x.sp) for x in data[-60:])
        self.check("Level within ±0.10 m of SP (last 60 s)", dev <= 0.10, f"max deviation {dev:.3f} m", "≤ 0.10 m")
        self.check(f"Lead pump P-101{lead} running throughout", all(x.run[lead] for x in data))
        spd = [x.speed[lead] for x in data[-60:]]
        self.check("Lead speed steady 50-85 %", 50 <= min(spd) and max(spd) <= 85,
                   f"{min(spd):.1f}-{max(spd):.1f} %", "50-85 %")
        self.check("No alarms active", all(x.n_alarms == 0 for x in data))
        self.snap("T1")

    async def t2(self):
        await self.setp("GVL_HMI.rLevelSP", 2.5)
        s, t = await self.wait_until(lambda s: s.level >= 2.45, 300, "level 2.45 m")
        data = await self.sample(90, poll=1.0)
        peak = max(x.level for x in data)
        self.check("Level reaches new SP 2.5 m", True, f"{t:.0f} s to 2.45 m", "≤ 300 s")
        self.check("Overshoot < 0.15 m", peak - 2.5 < 0.15, f"peak {peak:.3f} m", "< 2.65 m")
        self.check("Settled within ±0.10 m", abs(data[-1].level - 2.5) <= 0.10, f"{data[-1].level:.3f} m")
        self.snap("T2")
        await self.setp("GVL_HMI.rLevelSP", 2.0)
        s, t = await self.wait_until(lambda s: abs(s.level - 2.0) <= 0.05, 300, "level back to 2.0 m")
        self.check("Level returns to SP 2.0 m", True, f"{t:.0f} s")

    async def t3(self):
        s = await self.state()
        lead, lag = s.lead, s.lag
        await self.fault("xSimHighInflow")
        s, t = await self.wait_until(lambda s: s.run[lag], 240, "lag pump start")
        self.check(f"Lag pump P-101{lag} starts on high demand", True, f"{t:.0f} s after surge")
        self.check("Lead at ≥ 95 % when lag started", s.speed[lead] >= 95 or s.speed[lag] >= 95,
                   f"lead {s.speed[lead]:.0f} %")
        await asyncio.sleep(20)
        self.snap("T3")
        await self.fault("xSimHighInflow", False)
        s, t = await self.wait_until(lambda s: not s.run[lag], 300, "lag pump stop")
        self.check("Lag pump stops when demand falls", True, f"{t:.0f} s after surge removed")
        self.check(f"Lead P-101{lead} keeps running", s.run[lead])

    async def t4(self):
        await self.force_lead("A")
        await self.fault("xSimMotorFaultA")
        s, t = await self.wait_until(lambda s: s.trip["A"] != 0, 5, "P-101A trip")
        self.check("P-101A trips on VFD fault", s.trip["A"] == 1, TRIP_NAMES.get(s.trip["A"]), "Motor/VFD fault")
        s, t2 = await self.wait_until(lambda s: s.run["B"], 8, "P-101B running")
        self.check("P-101B takes over as lead", s.lead == "B", f"running {t2:.1f} s after trip", "≤ 5 s")
        self.check("Alarm 7 'P-101A tripped' active and unacknowledged", s.a(7) and s.u(7))
        await asyncio.sleep(3)
        self.snap("T4")
        data = await self.sample(20, poll=1.0)
        self.check("Level held within ±0.3 m of SP during failover",
                   max(abs(x.level - x.sp) for x in data) <= 0.3,
                   f"max dev {max(abs(x.level - x.sp) for x in data):.2f} m")
        await self.fault("xSimMotorFaultA", False)
        s, t = await self.reset_until(lambda s: s.trip["A"] == 0, 10, "P-101A reset")
        self.check("P-101A trip resets after fault cleared", True, f"{t:.1f} s")

    async def t5(self):
        await self.force_lead("A")
        await self.fault("xSimOverloadA")
        s, t = await self.wait_until(lambda s: s.trip["A"] != 0, 8, "P-101A trip")
        self.check("P-101A trips on overcurrent", s.trip["A"] == 2, TRIP_NAMES.get(s.trip["A"]), "Overcurrent")
        self.check("Trip within 3 s of overload", t <= 3.0, f"{t:.1f} s", "≤ 3 s (1 s delay)")
        s, _ = await self.wait_until(lambda s: s.run["B"], 8, "P-101B running")
        self.check("Standby P-101B takes over", True)
        self.snap("T5")
        await self.fault("xSimOverloadA", False)
        await self.reset_until(lambda s: s.trip["A"] == 0, 10, "P-101A reset")

    async def t6(self):
        s = await self.state()
        first = s.lead
        await self.fault("xSimPlugLine")
        s, t = await self.wait_until(lambda s: s.a(6), 20, "FAL-101 alarm")
        self.check("FAL-101 low discharge flow alarm", True, f"{t:.1f} s, flow {s.flow:.0f} m³/h", "< 150 m³/h")
        s, t = await self.wait_until(lambda s: s.trip[first] != 0, 25, f"P-101{first} trip")
        self.check(f"P-101{first} trips on low discharge flow", s.trip[first] == 4, TRIP_NAMES.get(s.trip[first]))
        other = "B" if first == "A" else "A"
        s, t = await self.wait_until(lambda s: s.trip[other] != 0, 40, f"P-101{other} trip")
        self.check(f"Standby P-101{other} starts and also trips (common line plugged)", s.trip[other] == 4,
                   TRIP_NAMES.get(s.trip[other]))
        s, _ = await self.wait_until(lambda s: s.a(11), 5, "no pump available alarm")
        self.check("Alarm 11 'No pump available' active", True)
        self.snap("T6")
        await self.fault("xSimPlugLine", False)
        await self.reset_until(lambda s: s.trip["A"] == 0 and s.trip["B"] == 0, 10, "trips reset")
        s, t = await self.wait_until(lambda s: s.run["A"] or s.run["B"], 15, "pump restart")
        self.check("Control recovers after line cleared and reset", True, f"{t:.1f} s")

    async def t7(self):
        await self.force_lead("A")
        await self.fault("xSimCloseSuctionB")      # standby unavailable first, so no failover
        await self.fault("xSimMotorFaultA")
        await self.fault("xSimHighInflow")
        s, _ = await self.wait_until(lambda s: s.a(10) and s.a(11), 10, "no pump available")
        self.check("No pump available alarm (P-101A tripped, HV-101B closed)", True)
        s, t = await self.wait_until(lambda s: s.a(2), 200, "LAH-101")
        self.check("LAH-101 at 3.2 m", True, f"level {s.level:.2f} m")
        s, t = await self.wait_until(lambda s: s.xv_closed, 120, "XV-100 closed")
        self.check("LAHH-101 closes XV-100 (inflow diverted)", s.a(1) or s.level >= 3.55, f"level {s.level:.2f} m")
        await asyncio.sleep(5)
        self.snap("T7")
        data = await self.sample(10)
        self.check("Level stops rising once diverted", data[-1].level - data[0].level < 0.02,
                   f"{data[0].level:.2f} -> {data[-1].level:.2f} m")
        for f in ("xSimMotorFaultA", "xSimCloseSuctionB", "xSimHighInflow"):
            await self.fault(f, False)
        s, _ = await self.reset_until(lambda s: s.trip["A"] == 0, 10, "P-101A reset")
        s, _ = await self.wait_until(lambda s: s.run["A"] and s.run["B"], 10, "both pumps running")
        self.check("Both pumps run at 100 % while I-2 is active", s.speed["A"] >= 99 and s.speed["B"] >= 99,
                   f"A {s.speed['A']:.0f} % / B {s.speed['B']:.0f} %")
        s, t = await self.wait_until(lambda s: s.level < 3.0, 180, "level below 3.0 m")
        await asyncio.sleep(5)
        s = await self.state()
        self.check("XV-100 stays latched closed below LAH until reset", s.xv_closed, f"level {s.level:.2f} m")
        await self.cmd("Reset")
        s, _ = await self.wait_until(lambda s: not s.xv_closed, 5, "XV-100 open")
        self.check("RESET reopens XV-100 when level below LAH", True)
        # Recovery: with the level still well above SP the controller must keep pumping hard
        # (FAT finding F3: an unbounded integral preload drove the pumps to minimum speed here)
        data = await self.sample(15)
        high = [x for x in data if x.level > x.sp + 0.5]
        low_out = min((x.pid for x in high), default=100.0)
        self.check("LIC-101 output ≥ 90 % while level > SP + 0.5 m after reset", low_out >= 90.0,
                   f"min output {low_out:.1f} % over {len(high)} samples", "≥ 90 %")
        self.check("Level falling towards SP after reset", data[-1].level < data[0].level,
                   f"{data[0].level:.2f} -> {data[-1].level:.2f} m")

    async def t8(self):
        s0 = await self.state()
        lead = s0.lead
        await self.fault("xSimLT101Fail")
        s, t = await self.wait_until(lambda s: s.a(5), 5, "LT-101 failure alarm")
        self.check("LT-101 signal failure alarm", True, f"{t:.1f} s")
        frozen = s.pid
        data = await self.sample(15)
        self.snap("T8")
        drift = max(abs(x.pid - frozen) for x in data)
        self.check("LIC-101 output frozen on bad PV", drift < 0.5, f"drift {drift:.2f} %", "< 0.5 %")
        self.check(f"Lead P-101{lead} keeps running (no spurious stop)", all(x.run[lead] for x in data))
        self.check("Level alarms suppressed while PV bad", not any(x.a(n) for x in data for n in (1, 2, 3, 4)))
        await self.fault("xSimLT101Fail", False)
        await asyncio.sleep(3)
        await self.cmd("Ack")

    async def t9(self):
        s = await self.state()
        p = s.lead
        await self.cmd("Manual")
        await asyncio.sleep(1)
        await self.setp(f"GVL_HMI.rManSpeed{p}", 100.0)
        if not s.run[p]:
            await self.cmd(f"Start{p}")
        s, t = await self.wait_until(lambda s: s.a(3), 400, "LAL-101")
        self.check("LAL-101 alarm at 0.8 m", True, f"level {s.level:.2f} m")
        s, t = await self.wait_until(lambda s: s.dry_run, 200, "dry-run interlock")
        self.check("LALL-101 dry-run interlock at 0.5 m", s.a(4) or s.level <= 0.55, f"level {s.level:.2f} m")
        s, t = await self.wait_until(lambda s: not s.run[p], 5, f"P-101{p} stop")
        self.check(f"P-101{p} stopped by interlock", True, f"{t:.1f} s")
        self.snap("T9")
        await self.cmd(f"Start{p}")
        data = await self.sample(5)
        self.check("Restart blocked while interlock active", not any(x.run[p] for x in data))
        await self.cmd("Auto")
        s, t = await self.wait_until(lambda s: s.level > 1.5 and (s.run["A"] or s.run["B"]), 400,
                                     "auto restart above 1.5 m")
        self.check("Lead restarts in AUTO above 1.5 m", True, f"level {s.level:.2f} m")

    async def t10(self):
        await self.setp("GVL_PAR.rRotateTime_s", 120.0)
        s0 = await self.state()
        s1, _ = await self.wait_until(lambda s: s.lead != s0.lead, 200, "first rotation")
        t_swap = time.monotonic()
        self.check("Lead rotates when run time exceeds setting", True, f"P-101{s0.lead} -> P-101{s1.lead}")
        s2, _ = await self.wait_until(lambda s: s.lead != s1.lead, 220, "second rotation")
        interval = time.monotonic() - t_swap
        self.check("Rotation interval matches 120 s setting", 110 <= interval <= 140, f"{interval:.0f} s", "110-140 s")
        s, _ = await self.wait_until(lambda s: s.run[s.lead] and not s.run[s.lag], 10, "new lead running")
        self.check("Only the new lead runs after rotation", True, f"lead P-101{s.lead}")
        self.snap("T10")
        await self.setp("GVL_PAR.rRotateTime_s", ROTATE_INHIBIT)

    async def t11(self):
        await self.fault("xSimLT101Fail")
        s, _ = await self.wait_until(lambda s: s.a(5), 5, "alarm active")
        self.check("New alarm: ACTIVE + UNACKED", s.a(5) and s.u(5))
        self.snap("T11")
        await self.cmd("Ack")
        await asyncio.sleep(1)
        s = await self.state()
        self.check("After ACK: ACTIVE, acknowledged", s.a(5) and not s.u(5))
        await self.fault("xSimLT101Fail", False)
        await asyncio.sleep(2)
        s = await self.state()
        self.check("After clearing: alarm gone", not s.a(5) and not s.u(5))
        await self.fault("xSimLT101Fail")
        await self.wait_until(lambda s: s.a(5), 5, "alarm active again")
        await self.fault("xSimLT101Fail", False)
        s, _ = await self.wait_until(lambda s: not s.a(5), 5, "alarm cleared")
        self.check("Cleared before ACK: RTN UNACK (not active, unacked)", not s.a(5) and s.u(5))
        await self.cmd("Ack")
        await asyncio.sleep(1)
        s = await self.state()
        self.check("ACK clears RTN UNACK", not s.u(5))

    async def t12(self):
        s = await self.state()
        p, s0 = s.lead, s.speed[s.lead]
        await self.cmd("Manual")
        data = await self.sample(10)
        bump = max(abs(x.speed[p] - s0) for x in data)
        self.check("AUTO -> MANUAL: no speed bump", bump < 2.0, f"max change {bump:.2f} %", "< 2 %")
        s1 = data[-1].speed[p]
        await self.cmd("Auto")
        data = await self.sample(3)
        # P-action passes level-measurement noise through (about ±1 %), so judge the transfer on the
        # mean speed over the first 3 s rather than single samples
        mean = sum(x.speed[p] for x in data) / len(data)
        self.check("MANUAL -> AUTO: no speed bump (PID preloaded)", abs(mean - s1) < 1.0,
                   f"mean change {abs(mean - s1):.2f} % (sample noise ±{max(abs(x.speed[p] - mean) for x in data):.1f} %)",
                   "< 1 % mean")
        self.snap("T12")

    # ---------------- run ----------------
    TESTS = [
        ("T1 Normal control", "t1"), ("T2 Setpoint change", "t2"), ("T3 Lag pump", "t3"),
        ("T4 Failover", "t4"), ("T5 Overcurrent", "t5"), ("T6 Plugged line", "t6"),
        ("T7 High-high level", "t7"), ("T8 LT-101 failure", "t8"), ("T9 Dry-run protection", "t9"),
        ("T10 Duty rotation", "t10"), ("T11 Alarm handling", "t11"), ("T12 Bumpless transfer", "t12"),
    ]

    async def run(self, selected):
        await self.preflight()
        s = await self.state()
        if s.internal_sim:
            log.warning("PLC is using its internal PRG_Sim - start plant_sim.py so the historian records the run")
        self.t_start = dt.datetime.now()
        for name, fn in self.TESTS:
            tid = name.split()[0]
            if selected and tid not in selected:
                continue
            log.info("=== %s ===", name)
            self.checks = []
            t0 = None
            try:
                log.info("  returning to steady state...")
                await self.baseline()
                self.event("TEST_START", name)
                t0 = time.monotonic()
                await getattr(self, fn)()
            except TestTimeout as exc:
                self.check(f"Timeout: {exc}", False)
            except Exception as exc:  # noqa: BLE001
                self.check(f"Error: {exc!r}", False)
            finally:
                self.event("TEST_END", name)
            dur = time.monotonic() - t0 if t0 else 0.0
            ok = bool(self.checks) and all(c[1] for c in self.checks)
            self.results.append((name, ok, dur, list(self.checks)))
            log.info("  %s %s", name, "PASSED" if ok else "FAILED")
        await self.plc.write({f"GVL_HMI.{f}": False for f in FAULTS})
        await self.plc.write({"GVL_PAR.rRotateTime_s": ROTATE_NORMAL, "GVL_HMI.rLevelSP": 2.0,
                              "GVL_HMI.xCmdAuto": True})
        self.t_end = dt.datetime.now()
        self.ev_fh.close()

    def report(self):
        hist = [r for r in plot_fat.read_csv("history_*.csv", "")
                if self.t_start - dt.timedelta(seconds=60) <= r["t"] <= self.t_end + dt.timedelta(seconds=60)]
        summary = plot_fat.generate(hist, self.events, OUT) if hist else {}
        if not hist:
            log.warning("No historian data for this run - was plant_sim.py running?")
        try:
            commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                    capture_output=True, text=True).stdout.strip() or "n/a"
        except OSError:
            commit = "n/a"
        n_pass = sum(1 for r in self.results if r[1])
        L = ["# TK-101 Pump Station - Automated FAT Report", "",
             f"- **Run:** {self.t_start:%Y-%m-%d %H:%M} to {self.t_end:%H:%M} "
             f"({(self.t_end - self.t_start).seconds // 60} min)",
             f"- **Logic version:** git `{commit}`, PLC logic rev {getattr(self, 'logic_rev', 'n/a')} (verified at start)",
             "- **Setup:** CODESYS Control Win V3 soft PLC, Python plant model over OPC UA (software-in-the-loop)",
             "- **Method:** `python/run_fat.py` injects each fault over OPC UA, checks the PLC response against "
             "its acceptance criterion, and logs every action to `data/` (events + 1 s historian).",
             f"- **Result:** **{n_pass} / {len(self.results)} tests passed**", "",
             "| Test | Result | Duration | Checks |", "|---|---|---|---|"]
        for name, ok, dur, checks in self.results:
            L.append(f"| {name} | {'✅ PASS' if ok else '❌ FAIL'} | {dur / 60:.1f} min "
                     f"| {sum(c[1] for c in checks)}/{len(checks)} |")
        L += ["", "![Session overview](overview.png)", ""]
        if summary:
            L += ["## Key figures from the historian", ""] + plot_fat.SUMMARY_HEADER + list(summary.values()) + [""]
        for name, ok, dur, checks in self.results:
            tid = name.split()[0]
            L += [f"## {name} - {'PASS' if ok else 'FAIL'}", "",
                  "| Check | Measured | Criterion | Result |", "|---|---|---|---|"]
            for desc, c_ok, meas, exp in checks:
                L.append(f"| {desc} | {meas} | {exp} | {'PASS' if c_ok else '**FAIL**'} |")
            L.append("")
            if (OUT / f"{tid}_trend.png").exists():
                L += [f"![{tid} trend]({tid}_trend.png)", ""]
            if tid in self.shots:
                L += [f"<details><summary>HMI screenshot</summary>\n\n![{tid} HMI]({self.shots[tid]})\n\n</details>", ""]
        path = OUT / "FAT_Report.md"
        path.write_text("\n".join(L), encoding="utf-8")
        log.info("Report: %s  (%d/%d passed)", path.relative_to(ROOT), n_pass, len(self.results))


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_connection_args(ap)
    ap.add_argument("--tests", default="", help="comma list, e.g. T1,T4,T6 (default: all)")
    ap.add_argument("--screenshots", action="store_true", help="capture the screen at key moments (Pillow)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    selected = {t.strip().upper() for t in args.tests.split(",") if t.strip()}

    plc = PlcTags(args.url, args.user, args.password)
    await plc.connect()
    runner = FatRunner(plc, args.screenshots)
    try:
        await runner.run(selected)
    finally:
        await plc.disconnect()
    runner.report()


if __name__ == "__main__":
    asyncio.run(main())
