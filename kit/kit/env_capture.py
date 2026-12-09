# -*- coding: utf-8 -*-
"""Usage: python -I kit/env_capture.py <work_dir>
Records machine and software metadata into <work_dir>/env.json. The hostname is stored only as the first 16 hex of its
sha256 (enough to tell machines apart, not to identify them); no user names, no network identifiers."""
import ctypes
import hashlib
import datetime
import os
import platform
import socket
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C


def cpu_name():
    if sys.platform.startswith("win"):
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            return platform.processor()
    try:
        for line in open("/proc/cpuinfo", encoding="utf-8"):
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def ram_gb():
    if sys.platform.startswith("win"):
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return round(m.ullTotalPhys / 2 ** 30, 1)
    for line in open("/proc/meminfo", encoding="utf-8"):
        if line.startswith("MemTotal"):
            return round(int(line.split()[1]) / 2 ** 20, 1)
    return None


def git_hash():
    try:
        r = subprocess.run(["git", "-C", C.KIT, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def main(work):
    os.makedirs(work, exist_ok=True)
    freeze = subprocess.run([sys.executable, "-m", "pip", "freeze", "--all"], capture_output=True, text=True).stdout.split()
    import numpy
    cfg = numpy.show_config(mode="dicts") if hasattr(numpy, "show_config") else None
    env = {"captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "hostname_sha256_16": hashlib.sha256(socket.gethostname().encode("utf-8")).hexdigest()[:16], "os": platform.platform(), "machine": platform.machine(),
           "cpu": cpu_name(), "logical_cpus": os.cpu_count(), "ram_gb": ram_gb(),
           "python": sys.version, "python_executable_in_venv": sys.prefix != sys.base_prefix,
           "pip_freeze": freeze, "numpy_blas": (cfg or {}).get("Build Dependencies", {}).get("blas"),
           "kit_sha256sums_sha256": C.sha256_file(os.path.join(C.KIT, "KIT_SHA256SUMS.txt"), True),
           "kit_git_head": git_hash(), "prereg_ok": C.prereg_ok()[0]}
    C.dump_json(env, os.path.join(work, "env.json"))
    for k in ("hostname_sha256_16", "os", "cpu", "logical_cpus", "ram_gb", "python", "kit_sha256sums_sha256", "prereg_ok"):
        print(f"{k}: {env[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
