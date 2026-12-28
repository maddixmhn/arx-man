"""What this computer can carry: memory, graphics memory, disk, load."""
import os, platform, re, shutil, subprocess, time
from pathlib import Path

GB = 1e9


def _out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _memory():
    if platform.system() == "Darwin":
        total = int(_out("sysctl", "-n", "hw.memsize") or 0)
        pages = dict(re.findall(r"Pages (free|inactive|speculative):\s+(\d+)", _out("vm_stat")))
        return total, sum(map(int, pages.values())) * os.sysconf("SC_PAGE_SIZE")
    info = dict(re.findall(r"^(\w+):\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M))
    return int(info["MemTotal"]) * 1024, int(info["MemAvailable"]) * 1024


def _gpus():
    found = []
    for line in _out("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits").splitlines():
        name, _, mib = line.rpartition(",")
        if mib.strip().isdigit():
            found.append({"name": name.strip(), "memory": int(mib) * 1048576})
    for f in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):  # AMD
        size = int(f.read_text() or 0)
        if size > 2 * GB:
            found.append({"name": "AMD graphics", "memory": size})
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        found.append({"name": "Apple graphics, shared memory", "memory": int(_memory()[0] * 0.7), "shared": True})
    return found


def _cpu():
    return re.sub(r"\((R|TM)\)| CPU| @.*", "", _cpu_name()).strip()


def _cpu_name():
    if platform.system() == "Darwin":
        return _out("sysctl", "-n", "machdep.cpu.brand_string").strip()
    m = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
    return m[1].strip() if m else platform.machine()


_fixed = None


def look():
    """The slow facts are read once; memory, disk and load are fresh on every call."""
    global _fixed
    _fixed = _fixed or {"cpu": _cpu(), "cores": os.cpu_count(), "gpus": _gpus(), "system": platform.system(), "host": platform.node()}
    total, free = _memory()
    disk = shutil.disk_usage(Path.home())
    return {**_fixed, "memory": total, "memoryFree": free, "disk": disk.free, "load": round(os.getloadavg()[0] / (os.cpu_count() or 1), 2), "at": int(time.time())}
