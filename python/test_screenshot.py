"""Quick check of the HMI screenshot capture: python test_screenshot.py
Saves test_screenshot.png next to this script. hmi.py must be open (it can be covered by other windows)."""
import ctypes
from pathlib import Path

from run_fat import FatRunner

hwnd = FatRunner._find_window("TK-101")
print("Windows with 'TK-101' in the title:", [t for _, t in FatRunner._windows_found] or "none")
if not hwnd:
    print("HMI window not found: is hmi.py running?")
elif ctypes.windll.user32.IsIconic(ctypes.c_void_p(hwnd)):
    print("HMI window is minimised: restore it (it can stay behind other windows)")
else:
    img = FatRunner._print_window("TK-101")
    if img is None:
        print("Window found but PrintWindow returned nothing - tell Claude")
    else:
        import datetime as dt
        out = Path(__file__).with_name(f"test_screenshot_{dt.datetime.now():%H%M%S}.png")
        img.save(out)
        print(f"Saved {out} ({img.width} x {img.height})")
