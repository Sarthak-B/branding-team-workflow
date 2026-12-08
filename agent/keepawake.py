"""Keep the laptop awake while a job is running (and, for shared Studio laptops, while on the charger).

macOS: a short-lived `caffeinate -i` while busy (the service itself already runs under `caffeinate -s`, which
       holds off sleep whenever the Mac is on the charger).
Windows: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) while busy or shared-and-plugged-in.
The screen can still turn off; only system sleep is held off. Closing a laptop lid still sleeps it.
"""
from __future__ import annotations

import platform
import subprocess
import threading
import time

_SYS = platform.system()


def _on_ac() -> bool:
    if _SYS != "Windows":
        return False
    try:
        import ctypes

        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                        ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        s = SPS()
        ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
        return s.ACLineStatus == 1
    except Exception:
        return False


def start(busy, shared=lambda: False, every: float = 20.0):
    """busy(): True while a job runs. shared(): True while this laptop is shared with the team."""
    def loop():
        held = False
        mac_proc = None
        while True:
            try:
                want = bool(busy()) or (bool(shared()) and _on_ac())
                if _SYS == "Windows":
                    import ctypes
                    if want != held:
                        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if want else 0))
                        held = want
                elif _SYS == "Darwin":
                    if want and (mac_proc is None or mac_proc.poll() is not None):
                        mac_proc = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-t", "120"])
                    elif not want and mac_proc is not None and mac_proc.poll() is None:
                        mac_proc.terminate()
                        mac_proc = None
            except Exception:
                pass
            time.sleep(every)
    threading.Thread(target=loop, daemon=True, name="keepawake").start()
