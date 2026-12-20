"""Print local capacity counters in bytes without contacting a server or reading CI secrets."""
import json
from pathlib import Path
import shutil
import sys


def read_counter(path):
    """Return a non-negative counter, leaving missing and unlimited values unknown."""
    try:
        value = int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    return value if value >= 0 else None


def linux_memory(meminfo, cgroup):
    """Keep /proc availability separate from slack at the supplied cgroup v2 boundary."""
    try:
        lines = meminfo.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError):
        lines = []
    values = {}
    for line in lines:
        fields = line.split()
        if len(fields) == 3 and fields[2] == "kB" and fields[1].isdigit():
            values[fields[0]] = int(fields[1]) * 1024
    limit = read_counter(cgroup / "memory.max")
    used = read_counter(cgroup / "memory.current")
    remaining = None if limit is None or used is None else max(0, limit - used)
    return {
        "available_bytes": values.get("MemAvailable:"),
        "swap_free_bytes": values.get("SwapFree:"),
        "cgroup_remaining_bytes": remaining,
    }


def windows_available():
    """Read available physical memory from GlobalMemoryStatusEx."""
    import ctypes
    from ctypes import wintypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.DWORD),
            ("load", wintypes.DWORD),
            ("total_physical", ctypes.c_uint64),
            ("available_physical", ctypes.c_uint64),
            ("total_pagefile", ctypes.c_uint64),
            ("available_pagefile", ctypes.c_uint64),
            ("total_virtual", ctypes.c_uint64),
            ("available_virtual", ctypes.c_uint64),
            ("available_extended_virtual", ctypes.c_uint64),
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    query = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx
    query.argtypes = [ctypes.POINTER(MemoryStatus)]
    query.restype = wintypes.BOOL
    return status.available_physical if query(ctypes.byref(status)) else None


def snapshot():
    """Inspect the current filesystem and OS. Unknown counters do not grant capacity."""
    data = {
        "platform": sys.platform,
        "available_bytes": None,
        "swap_free_bytes": None,
        "cgroup_remaining_bytes": None,
        "disk_free_bytes": None,
    }
    try:
        data["disk_free_bytes"] = shutil.disk_usage(".").free
    except OSError:
        pass
    if sys.platform == "linux":
        data.update(linux_memory(Path("/proc/meminfo"), Path("/sys/fs/cgroup")))
    elif sys.platform == "win32":
        data["available_bytes"] = windows_available()
    return data


if __name__ == "__main__":
    print(json.dumps(snapshot(), sort_keys=True))
