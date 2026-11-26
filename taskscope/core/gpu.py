"""GPUs: uso geral (AMD/Intel via sysfs, NVIDIA via nvidia-smi) e uso por processo (fdinfo DRM)."""
from __future__ import annotations

import glob
import os
import re
import shutil
import time

from .util import read_file, run

VENDORS = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel", "0x1af4": "Virtio"}


def _pci_name(dev: str) -> str:
    """Nome da placa a partir do banco pci.ids do sistema (se existir)."""
    vendor = read_file(f"{dev}/vendor")
    device = read_file(f"{dev}/device")
    if not vendor or not device:
        return ""
    v, d = vendor[2:].lower(), device[2:].lower()
    for ids in ("/usr/share/hwdata/pci.ids", "/usr/share/misc/pci.ids", "/usr/share/pci.ids"):
        if not os.path.exists(ids):
            continue
        try:
            in_vendor = False
            with open(ids, errors="replace") as f:
                for line in f:
                    if not in_vendor:
                        if line.startswith(v + "  "):
                            in_vendor = True
                    else:
                        if line and not line.startswith("\t"):
                            break
                        if line.startswith("\t" + d + "  "):
                            name = line.split("  ", 1)[1].strip()
                            m = re.search(r"\[(.+?)\]", name)
                            return m.group(1) if m else name
        except OSError:
            pass
    return ""


class GpuInfo:
    def __init__(self, card: str):
        self.card = card                       # ex.: card0
        self.dev = os.path.realpath(f"/sys/class/drm/{card}/device")
        self.pci = os.path.basename(self.dev)
        self.vendor = VENDORS.get(read_file(f"{self.dev}/vendor"), "GPU")
        self.driver = os.path.basename(os.path.realpath(f"{self.dev}/driver")) if os.path.exists(
            f"{self.dev}/driver") else ""
        name = _pci_name(self.dev)
        self.name = f"{self.vendor} {name}".strip() if name else f"{self.vendor} ({self.driver or self.card})"
        self.util: float | None = None
        self.vram_used: int | None = None
        self.vram_total: int | None = None
        self.gtt_used: int | None = None
        self.gtt_total: int | None = None
        self.temp: float | None = None
        self.freq_mhz: float | None = None
        self.power_w: float | None = None
        self.driver_version = read_file("/sys/module/amdgpu/version") if self.driver == "amdgpu" else ""
        self._last_engine: tuple[float, int] | None = None

    def sample(self) -> None:
        d = self.dev
        busy = read_file(f"{d}/gpu_busy_percent")
        if busy.isdigit():
            self.util = float(busy)
        for attr, path in (("vram_used", "mem_info_vram_used"), ("vram_total", "mem_info_vram_total"),
                           ("gtt_used", "mem_info_gtt_used"), ("gtt_total", "mem_info_gtt_total")):
            v = read_file(f"{d}/{path}")
            if v.isdigit():
                setattr(self, attr, int(v))
        for hw in glob.glob(f"{d}/hwmon/hwmon*"):
            t = read_file(f"{hw}/temp1_input")
            if t.lstrip("-").isdigit():
                self.temp = int(t) / 1000
            p = read_file(f"{hw}/power1_average") or read_file(f"{hw}/power1_input")
            if p.isdigit():
                self.power_w = int(p) / 1e6
            f = read_file(f"{hw}/freq1_input")
            if f.isdigit():
                self.freq_mhz = int(f) / 1e6
        if self.freq_mhz is None:
            f = read_file(f"/sys/class/drm/{self.card}/gt_act_freq_mhz")   # Intel i915
            if f.isdigit():
                self.freq_mhz = float(f)


def discover() -> list[GpuInfo]:
    gpus = []
    for path in sorted(glob.glob("/sys/class/drm/card[0-9]*")):
        card = os.path.basename(path)
        if "-" in card:
            continue
        if not os.path.exists(f"{path}/device/vendor"):
            continue
        gpus.append(GpuInfo(card))
    return gpus


class NvidiaSmi:
    """Lê o uso das placas NVIDIA (driver proprietário) via nvidia-smi."""

    def __init__(self) -> None:
        self.ok = shutil.which("nvidia-smi") is not None
        self._last = 0.0
        self.data: dict[str, dict] = {}
        self.proc_mem: dict[int, int] = {}

    def sample(self, min_interval: float = 1.5) -> None:
        if not self.ok or time.monotonic() - self._last < min_interval:
            return
        self._last = time.monotonic()
        rc, out = run(["nvidia-smi", "--query-gpu=pci.bus_id,name,utilization.gpu,memory.used,"
                       "memory.total,temperature.gpu,clocks.gr,power.draw,driver_version",
                       "--format=csv,noheader,nounits"], timeout=4)
        if rc != 0:
            self.ok = rc != 127
            return
        self.data.clear()
        for line in out.splitlines():
            f = [x.strip() for x in line.split(",")]
            if len(f) < 9:
                continue

            def num(x):
                try:
                    return float(x)
                except ValueError:
                    return None
            bus = f[0].lower()[-12:]          # 0000:01:00.0
            self.data[bus] = {"name": f[1], "util": num(f[2]),
                              "vram_used": (num(f[3]) or 0) * 1024 * 1024 if num(f[3]) is not None else None,
                              "vram_total": (num(f[4]) or 0) * 1024 * 1024 if num(f[4]) is not None else None,
                              "temp": num(f[5]), "freq": num(f[6]), "power": num(f[7]), "driver": f[8]}
        rc, out = run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                       "--format=csv,noheader,nounits"], timeout=4)
        self.proc_mem.clear()
        if rc == 0:
            for line in out.splitlines():
                p = [x.strip() for x in line.split(",")]
                if len(p) == 2 and p[0].isdigit() and p[1].isdigit():
                    self.proc_mem[int(p[0])] = int(p[1]) * 1024 * 1024

    def apply(self, gpu: GpuInfo) -> None:
        d = self.data.get(gpu.pci.lower()[-12:])
        if not d:
            return
        gpu.name = d["name"] if d["name"].startswith("NVIDIA") else "NVIDIA " + d["name"]
        gpu.util, gpu.vram_used, gpu.vram_total = d["util"], d["vram_used"], d["vram_total"]
        gpu.temp, gpu.freq_mhz, gpu.power_w = d["temp"], d["freq"], d["power"]
        gpu.driver_version = d["driver"]


class DrmClients:
    """Uso de GPU por processo pelos contadores drm-engine-* de /proc/<pid>/fdinfo."""

    def __init__(self) -> None:
        self.prev: dict[tuple, tuple[float, dict]] = {}
        self.known: dict[int, list[str]] = {}     # pid -> fds que apontam para /dev/dri
        self.rounds = 0

    def _dri_fds(self, pids) -> dict[int, list[str]]:
        """Varre todos os processos só de vez em quando; no resto usa os já conhecidos."""
        self.rounds += 1
        if self.rounds % 5 != 1:
            return self.known
        found: dict[int, list[str]] = {}
        for pid in pids:
            fd_dir = f"/proc/{pid}/fd"
            try:
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            for fd in fds:
                try:
                    if os.readlink(f"{fd_dir}/{fd}").startswith("/dev/dri/"):
                        found.setdefault(pid, []).append(fd)
                except OSError:
                    continue
        self.known = found
        return found

    def sample(self, pids) -> tuple[dict[int, float], dict[int, int], dict[str, float]]:
        now = time.monotonic()
        util: dict[int, float] = {}
        mem: dict[int, int] = {}
        per_pdev: dict[str, float] = {}
        seen = set()
        cur: dict[tuple, tuple[float, dict]] = {}
        for pid, fds in list(self._dri_fds(pids).items()):
            for fd in fds:
                info = read_file(f"/proc/{pid}/fdinfo/{fd}")
                if "drm-client-id" not in info:
                    continue
                kv = {}
                for line in info.splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        kv[k.strip()] = v.strip()
                key = (kv.get("drm-pdev", ""), kv.get("drm-client-id"))
                if key in seen:
                    continue
                seen.add(key)
                engines = {}
                for k, v in kv.items():
                    if k.startswith("drm-engine-") and not k.startswith("drm-engine-capacity"):
                        try:
                            engines[k[11:]] = int(v.split()[0])
                        except (ValueError, IndexError):
                            pass
                    elif k.startswith("drm-cycles-"):
                        pass
                    elif k in ("drm-memory-vram", "drm-resident-vram0", "drm-resident-local0"):
                        try:
                            num, *unit = v.split()
                            mult = {"KiB": 1024, "MiB": 1 << 20, "GiB": 1 << 30}.get(unit[0] if unit else "", 1)
                            mem[pid] = mem.get(pid, 0) + int(num) * mult
                        except ValueError:
                            pass
                cur[key] = (now, engines)
                prev = self.prev.get(key)
                if prev:
                    dt = (now - prev[0]) * 1e9
                    if dt > 0:
                        best = 0.0
                        for eng, ns in engines.items():
                            d = ns - prev[1].get(eng, ns)
                            if d > 0:
                                best = max(best, d / dt * 100)
                        best = min(best, 100.0)
                        util[pid] = max(util.get(pid, 0.0), best)
                        pdev = key[0]
                        per_pdev[pdev] = min(100.0, per_pdev.get(pdev, 0.0) + best)
        self.prev = cur
        return util, mem, per_pdev
