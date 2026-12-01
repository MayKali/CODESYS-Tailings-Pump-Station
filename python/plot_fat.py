"""Build FAT evidence from the historian and the HMI event log.

Reads data/history_*.csv (plant_sim.py, 1 s) and data/events_*.csv (hmi.py:
test START/END markers, operator commands, fault injections) and writes:

    docs/fat/overview.png        whole session with each test shaded
    docs/fat/T<n>_trend.png      one figure per test (20 s before start to 20 s after end)
    docs/fat/fat_summary.md      per-test key figures to paste into the FAT record

Usage:  python plot_fat.py            (all sessions in data/)
        python plot_fat.py 20261201   (only files whose name contains this text)
"""
import csv
import datetime as dt
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "docs" / "fat"
LIMITS = {"LAHH 3.6": 3.6, "LAH 3.2": 3.2, "LAL 0.8": 0.8, "LALL 0.5": 0.5}
TRIPS = {0: "-", 1: "Motor/VFD fault", 2: "Overcurrent", 3: "Fail to start", 4: "Low discharge flow"}
FAULT_LABEL = {"xSimPlugLine": "Plugged line", "xSimMotorFaultA": "P-101A VFD fault",
               "xSimOverloadA": "P-101A overload", "xSimLT101Fail": "LT-101 failure",
               "xSimHighInflow": "Inflow surge", "xSimCloseSuctionB": "HV-101B closed"}
PAD = dt.timedelta(seconds=20)

plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})


def read_csv(pattern: str, filt: str) -> list[dict]:
    rows = []
    for path in sorted(DATA.glob(pattern)):
        if filt and filt not in path.name:
            continue
        with open(path, newline="") as fh:
            for r in csv.DictReader(fh):
                r["t"] = dt.datetime.fromisoformat(r["timestamp"])
                rows.append(r)
    rows.sort(key=lambda r: r["t"])
    return rows


def col(rows, name, cast=float):
    out = []
    for r in rows:
        try:
            out.append(cast(r[name]))
        except (KeyError, TypeError, ValueError):
            out.append(float("nan"))
    return out


def test_windows(events):
    """Pair TEST_START / TEST_END into (name, start, end)."""
    tests, open_t = [], {}
    for e in events:
        if e["event"] == "TEST_START":
            open_t[e["detail"]] = e["t"]
        elif e["event"] == "TEST_END" and e["detail"] in open_t:
            tests.append((e["detail"], open_t.pop(e["detail"]), e["t"]))
    for name, start in open_t.items():          # started but never ended
        tests.append((name, start, None))
    return sorted(tests, key=lambda x: x[1])


def plot_window(hist, events, title, start, end, path, bands=None, annotate=True, focus=None):
    rows = [r for r in hist if start <= r["t"] <= end]
    if len(rows) < 2:
        print(f"  skipped {title}: no historian data in window")
        return None
    t = [r["t"] for r in rows]
    fig, ax = plt.subplots(4, 1, figsize=(11, 8.5), sharex=True,
                           gridspec_kw={"height_ratios": [3, 2, 2, 1.4]})
    fig.suptitle(title, fontsize=12, fontweight="bold", x=0.01, ha="left")

    # 1 level
    ax[0].plot(t, col(rows, "level_meas_m"), color="#1F3F73", lw=1.6, label="LT-101 level")
    ax[0].plot(t, col(rows, "level_sp_m"), color="black", lw=1, ls="--", label="Setpoint")
    for name, y in LIMITS.items():
        ax[0].axhline(y, color="#C0504D" if "HH" in name or "LL" in name else "#E0A030",
                      lw=0.8, ls=":")
        ax[0].text(1.002, y, name, transform=ax[0].get_yaxis_transform(), va="center", fontsize=7)
    ax[0].set_ylim(-0.6, 4.1)
    ax[0].set_ylabel("Level (m)")

    # 2 speeds
    ax[1].plot(t, col(rows, "speed_a"), color="#404040", lw=1.2, label="P-101A speed")
    ax[1].plot(t, col(rows, "speed_b"), color="#909090", lw=1.2, ls="--", label="P-101B speed")
    ax[1].plot(t, col(rows, "pid_out"), color="#1F3F73", lw=0.8, alpha=0.6, label="LIC-101 output")
    ax[1].set_ylim(-5, 105)
    ax[1].set_ylabel("Speed (%)")

    # 3 flow and current
    ax[2].plot(t, col(rows, "flow_m3h"), color="#1F3F73", lw=1.2, label="FT-101 flow")
    ax[2].plot(t, col(rows, "inflow_m3h"), color="#1F3F73", lw=0.8, ls=":", label="Inflow")
    ax[2].axhline(150, color="#E0A030", lw=0.8, ls=":")
    ax[2].set_ylabel("Flow (m³/h)")
    ax2b = ax[2].twinx()
    ax2b.plot(t, col(rows, "current_a"), color="#C0504D", lw=0.9, label="P-101A current")
    ax2b.plot(t, col(rows, "current_b"), color="#E08080", lw=0.9, ls="--", label="P-101B current")
    ax2b.axhline(100, color="#C0504D", lw=0.6, ls=":")
    ax2b.set_ylabel("Current (A)")
    ax2b.set_ylim(0, 200)

    # 4 discrete: running, interlocks, alarms
    discrete = [("run_a", "P-101A running", "#404040"), ("run_b", "P-101B running", "#909090"),
                ("xv100_closed", "XV-100 closed", "#C0504D"), ("dry_run_ilk", "Dry-run interlock", "#E0A030")]
    for k, (c, label, colour) in enumerate(discrete):
        base = k * 1.2
        ax[3].step(t, [base + 0.8 * v for v in col(rows, c)], where="post", color=colour, lw=1.4)
        ax[3].axhline(base, color="#DDDDDD", lw=0.5)
    ax[3].set_yticks([k * 1.2 + 0.4 for k in range(4)], [d[1] + " (off/on)" for d in discrete])
    ax[3].set_ylim(-0.3, 4.9)
    ax[3].grid(False)

    # fault injection shading and event markers
    fault_cols = [c for c in FAULT_LABEL if c in rows[0]]
    n_lab = 0
    for c in fault_cols:
        on = col(rows, c)
        i = 0
        while i < len(on):
            in_focus = focus is None or (focus[0] - dt.timedelta(seconds=2) <= t[i] <= focus[1])
            if on[i] == 1 and in_focus:
                j = i
                while j < len(on) and on[j] == 1:
                    j += 1
                for a in ax:
                    a.axvspan(t[i], t[min(j, len(t) - 1)], color="#C0504D", alpha=0.08)
                if annotate:
                    ax[0].text(t[i], 3.95 - 0.28 * (n_lab % 3), FAULT_LABEL[c], fontsize=7,
                               color="#C0504D", va="top")
                    n_lab += 1
                i = j
            i += 1
    for e in events:
        if annotate and start <= e["t"] <= end and e["event"] in ("CMD", "SET"):
            for a in ax:
                a.axvline(e["t"], color="#606060", lw=0.6, ls="--", alpha=0.6)
            ax[3].text(e["t"], 4.75, e["detail"].replace("xCmd", ""), fontsize=6.5, rotation=90,
                       va="top", ha="right", color="#404040")
    if bands:
        for name, s, e in bands:
            for a in ax:
                a.axvspan(s, e, color="#1F3F73", alpha=0.05)
            ax[0].text(s, -0.5, name.split()[0], fontsize=7, color="#1F3F73")

    ax[0].legend(loc="lower right", fontsize=7, ncol=2, framealpha=0.85)
    ax[1].legend(loc="upper left", fontsize=7, ncol=3, framealpha=0.85)
    h1, l1 = ax[2].get_legend_handles_labels()
    h2, l2 = ax2b.get_legend_handles_labels()
    ax[2].legend(h1 + h2, l1 + l2, loc="upper left", fontsize=7, ncol=4, framealpha=0.8)
    ax[3].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
    ax[3].set_xlabel("Time")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    print(f"  wrote {path.relative_to(ROOT)}")
    return rows


def summarise(name, rows, start, end):
    lv = [v for v in col(rows, "level_meas_m") if v == v]
    trips = sorted({TRIPS.get(int(v), "?") for v in col(rows, "trip_a") + col(rows, "trip_b") if v == v and v > 0})
    return (f"| {name} | {start:%H:%M:%S} | {(end - start).seconds // 60}m{(end - start).seconds % 60:02d}s "
            f"| {min(lv):.2f} | {max(lv):.2f} | {max(col(rows, 'speed_a')):.0f} / {max(col(rows, 'speed_b')):.0f} "
            f"| {int(max(col(rows, 'alarms_active')))} | {', '.join(trips) or '-'} "
            f"| {'yes' if max(col(rows, 'xv100_closed')) else 'no'} |")


def generate(hist, events, out_dir=OUT):
    """Make overview + per-test plots and the summary table. Returns {test_name: summary_row}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tests = test_windows(events)
    print(f"{len(hist)} historian rows, {len(events)} events, {len(tests)} tests")
    plot_window(hist, events, "TK-101 pump station - FAT session overview",
                hist[0]["t"], hist[-1]["t"], out_dir / "overview.png",
                bands=[(n, s, e or hist[-1]["t"]) for n, s, e in tests], annotate=False)
    rows_out = {}
    for k, (name, s, e) in enumerate(tests):
        e = e or hist[-1]["t"]
        tag = name.split()[0]
        # pad by up to 20 s, but never into the neighbouring test
        prev_end = tests[k - 1][2] if k > 0 and tests[k - 1][2] else s - PAD
        next_start = tests[k + 1][1] if k + 1 < len(tests) else e + PAD
        w0, w1 = max(s - PAD, prev_end), min(e + PAD, next_start)
        rows = plot_window(hist, events, f"FAT {name}", w0, w1, out_dir / f"{tag}_trend.png", focus=(s, e))
        if rows:
            inner = [r for r in rows if s <= r["t"] <= e] or rows
            rows_out[name] = summarise(name, inner, s, e)
    return rows_out


SUMMARY_HEADER = ["| Test | Start | Duration | Level min (m) | Level max (m) | Max speed A / B (%) "
                  "| Max alarms active | Trips seen | XV-100 diverted |",
                  "|---|---|---|---|---|---|---|---|---|"]


def main():
    filt = sys.argv[1] if len(sys.argv) > 1 else ""
    hist = read_csv("history_*.csv", filt)
    events = read_csv("events_*.csv", filt)
    if not hist:
        sys.exit(f"No historian files in {DATA}")
    rows = generate(hist, events)
    (OUT / "fat_summary.md").write_text("# FAT summary (generated by plot_fat.py)\n\n"
                                        + "\n".join(SUMMARY_HEADER + list(rows.values())) + "\n")
    print(f"  wrote {(OUT / 'fat_summary.md').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
