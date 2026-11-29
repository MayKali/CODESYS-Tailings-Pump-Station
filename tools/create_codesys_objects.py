# -*- coding: utf-8 -*-
"""Create or update all PLC objects in the open CODESYS project from plc/*.st.

Run inside CODESYS (IronPython scripting engine):
    Tools > Scripting > Execute Script File...  -> pick this file
The project must be open and contain an Application (Standard project).
Safe to re-run: existing objects are overwritten with the file contents.
"""
from __future__ import print_function
import os
import io

# Folder that contains plc/ - edit if you moved the project
try:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
except NameError:
    ROOT = r"C:\Users\moham\Downloads\tailings-pump-station"
PLC_DIR = os.path.join(ROOT, "plc")

# (file, object name, kind)   kind: gvl | fb | prg
OBJECTS = [
    ("01_GVL_IO.st", "GVL_IO", "gvl"),
    ("02_GVL_HMI.st", "GVL_HMI", "gvl"),
    ("03_GVL_PAR.st", "GVL_PAR", "gvl"),
    ("04_FB_LimitHyst.st", "FB_LimitHyst", "fb"),
    ("05_FB_Alarm.st", "FB_Alarm", "fb"),
    ("06_FB_PI.st", "FB_PI", "fb"),
    ("07_FB_Pump.st", "FB_Pump", "fb"),
    ("08_PRG_Sim.st", "PRG_Sim", "prg"),
    ("09_PRG_Main.st", "PRG_Main", "prg"),
]

DECL_MARK = "DECLARATION (top pane)"
IMPL_MARK = "IMPLEMENTATION (bottom pane)"


def read(name):
    with io.open(os.path.join(PLC_DIR, name), "r", encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def split_pou(text):
    """Return (declaration, implementation) from a .st file with pane markers."""
    lines = text.split("\n")
    d = [i for i, l in enumerate(lines) if DECL_MARK in l][0]
    m = [i for i, l in enumerate(lines) if IMPL_MARK in l][0]
    decl = "\n".join(lines[d + 1:m]).strip() + "\n"
    impl = "\n".join(lines[m + 1:]).strip() + "\n"
    return decl, impl


def gvl_text(text):
    """Drop the instruction header; keep from the attribute line onward."""
    lines = text.split("\n")
    start = [i for i, l in enumerate(lines) if l.strip().startswith("{attribute")][0]
    return "\n".join(lines[start:]).strip() + "\n"


def find_child(app, name):
    hits = app.find(name, True)
    return hits[0] if hits else None


proj = projects.primary  # noqa: F821 - provided by CODESYS
if proj is None:
    raise Exception("Open the TailingsPumpStation project first.")
app = proj.active_application
print("Project:", proj.path)
print("Reading files from:", PLC_DIR)

for fname, name, kind in OBJECTS:
    text = read(fname)
    obj = find_child(app, name)
    if kind == "gvl":
        if obj is None:
            obj = app.create_gvl(name)
        obj.textual_declaration.replace(gvl_text(text))
    else:
        decl, impl = split_pou(text)
        if obj is None:
            ptype = PouType.FunctionBlock if kind == "fb" else PouType.Program  # noqa: F821
            obj = app.create_pou(name, ptype, ImplementationLanguages.st)  # noqa: F821
        obj.textual_declaration.replace(decl)
        obj.textual_implementation.replace(impl)
    print("OK  ", name)

# PLC_PRG just calls PRG_Main
plc_prg = find_child(app, "PLC_PRG")
if plc_prg is not None:
    plc_prg.textual_implementation.replace("PRG_Main();\n")
    print("OK   PLC_PRG -> PRG_Main();")
else:
    print("WARNING: PLC_PRG not found - add a call to PRG_Main() in your MainTask program.")

# MainTask interval 100 ms
task = find_child(app, "MainTask")
if task is not None:
    try:
        task.interval = "t#100ms"
        print("OK   MainTask interval = t#100ms")
    except Exception as exc:  # noqa: BLE001
        print("Set MainTask interval to t#100ms by hand (", exc, ")")

proj.save()
print("Saved. Building...")
app.build()
print("Done - check the Messages window (Build) for errors.")
