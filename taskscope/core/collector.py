"""Coleta periódica: processos e métricas do sistema (sem dependência do Qt)."""
from __future__ import annotations

import glob
import os
import platform
import pwd
import time
from dataclasses import dataclass, field

import psutil

from . import gpu as gpumod
from .desktop import DesktopIndex
from .netproc import NetPerProcess
from .util import read_file

MY_UID = os.getuid()
NCPU = psutil.cpu_count() or 1

# Lidos a cada amostra
_DYN = ["pid", "ppid", "status", "cpu_percent", "memory_info", "num_threads", "nice",
        "create_time", "cpu_times", "io_counters"]
# Não mudam durante a vida do processo: lidos uma vez e guardados
_STATIC = ["name", "exe", "cmdline", "username", "uids"]


@dataclass
class Proc:
    pid: int
    ppid: int
    name: str
    exe: str
    cmdline: list
    user: str
    uid: int
    status: str
    cpu: float               # % do total da máquina (como no Windows)
    mem: int                 # memória privada aproximada (RSS - compartilhada)
    rss: int
    vms: int
    shared: int
    threads: int
    nice: int
    create_time: float
    cpu_time: float
    read_bytes: int | None
    write_bytes: int | None
    disk_rate: float | None  # B/s
    net_rate: float = 0.0    # B/s
    gpu: float = 0.0         # %
    gpu_mem: int = 0
    kernel: bool = False
    cgroup: str = ""
    app_id: str = ""         # id do .desktop do app ao qual pertence
    app_root: int = 0        # PID raiz do grupo do app (0 = nenhum)


@dataclass
class AppGroup:
    root: int
    app_id: str
    name: str
    icon: str
    pids: list = field(default_factory=list)


@dataclass
class DiskStat:
    name: str
    model: str = ""
    size: int = 0
    rotational: bool = False
    removable: bool = False
    kind: str = "SSD"
    active: float = 0.0
    read_rate: float = 0.0
    write_rate: float = 0.0
    resp_ms: float = 0.0
    system: bool = False
    swap: bool = False
    mounts: list = field(default_factory=list)
    formatted: int = 0


@dataclass
class NetStat:
    name: str
    kind: str = "Ethernet"
    sent_rate: float = 0.0
    recv_rate: float = 0.0
    speed_mbps: int = 0
    up: bool = False
    ipv4: str = ""
    ipv6: str = ""
    mac: str = ""
    signal: int | None = None
    total_sent: int = 0
    total_recv: int = 0


@dataclass
class GpuStat:
    index: int
    name: str
    util: float | None
    vram_used: int | None
    vram_total: int | None
    shared_used: int | None
    shared_total: int | None
    temp: float | None
    freq_mhz: float | None
    power_w: float | None
    driver: str
    driver_version: str
    pci: str


@dataclass
class Snapshot:
    t: float
    dt: float
    procs: dict
    apps: list
    cpu_total: float
    cpu_cores: list
    cpu_freq: float
    mem: object
    swap: object
    meminfo: dict
    disks: list
    nets: list
    gpus: list
    n_procs: int
    n_threads: int
    n_handles: int
    uptime: float
    disk_total_rate: float
    net_total_rate: float
    gpu_max: float | None
    cpu_temp: float | None = None


def _meminfo() -> dict:
    out = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                parts = v.split()
                out[k] = int(parts[0]) * (1024 if len(parts) > 1 else 1)
    except OSError:
        pass
    return out


def cpu_static() -> dict:
    """Informações fixas da CPU (modelo, núcleos, caches, virtualização)."""
    info = {"model": platform.processor() or "CPU", "sockets": 1, "cores": psutil.cpu_count(False) or NCPU,
            "logical": NCPU, "virt": "Desabilitado", "vm": "Não", "base_mhz": 0, "max_mhz": 0,
            "l1": 0, "l2": 0, "l3": 0}
    txt = read_file("/proc/cpuinfo")
    phys = set()
    for line in txt.splitlines():
        if ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        if k == "model name" and info["model"] in ("CPU", "", "x86_64"):
            info["model"] = v
        elif k == "physical id":
            phys.add(v)
        elif k == "flags":
            fl = v.split()
            if "vmx" in fl or "svm" in fl:
                info["virt"] = "Habilitado"
            if "hypervisor" in fl:
                info["vm"] = "Sim"
    info["sockets"] = max(1, len(phys))
    base = read_file("/sys/devices/system/cpu/cpu0/cpufreq/base_frequency")
    mx = read_file("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")
    if base.isdigit():
        info["base_mhz"] = int(base) / 1000
    if mx.isdigit():
        info["max_mhz"] = int(mx) / 1000
        info["base_mhz"] = info["base_mhz"] or info["max_mhz"]
    if not info["base_mhz"]:
        try:
            f = psutil.cpu_freq()
            info["base_mhz"] = (f.max or f.current) if f else 0
        except Exception:
            pass
    # Caches: soma das instâncias únicas por nível.
    seen = set()
    for idx in glob.glob("/sys/devices/system/cpu/cpu*/cache/index*"):
        level = read_file(f"{idx}/level")
        ctype = read_file(f"{idx}/type")
        shared = read_file(f"{idx}/shared_cpu_list")
        size = read_file(f"{idx}/size")
        key = (level, ctype, shared)
        if not level or key in seen or ctype == "Instruction" and level != "1":
            continue
        seen.add(key)
        mult = 1024 if size.endswith("K") else (1 << 20) if size.endswith("M") else 1
        try:
            n = int(size.rstrip("KMG")) * mult
        except ValueError:
            continue
        info[f"l{level}"] = info.get(f"l{level}", 0) + n
    return info


def disk_static(name: str) -> DiskStat:
    d = DiskStat(name=name)
    base = f"/sys/block/{name}"
    d.model = (read_file(f"{base}/device/model") or read_file(f"{base}/device/name")
               or name).strip()
    vendor = read_file(f"{base}/device/vendor").strip()
    if vendor and vendor != "ATA" and not vendor.startswith("0x") and not d.model.startswith(vendor):
        d.model = f"{vendor} {d.model}"
    sectors = read_file(f"{base}/size")
    d.size = int(sectors) * 512 if sectors.isdigit() else 0
    d.rotational = read_file(f"{base}/queue/rotational") == "1"
    d.removable = read_file(f"{base}/removable") == "1"
    if name.startswith("nvme"):
        d.kind = "SSD (NVMe)"
    elif d.removable or "usb" in os.path.realpath(base):
        d.kind = "Removível"
    else:
        d.kind = "HDD" if d.rotational else "SSD"
    return d


def whole_disks() -> list[str]:
    out = []
    try:
        names = os.listdir("/sys/block")
    except OSError:
        return out
    for n in sorted(names):
        if n.startswith(("loop", "ram", "zram", "dm-", "sr", "fd", "md", "nbd")):
            continue
        if read_file(f"/sys/block/{n}/size", "0") in ("0", ""):
            continue
        out.append(n)
    return out


def _parent_disk(dev: str) -> str:
    """/dev/nvme0n1p2 → nvme0n1 (resolve também dm/LVM via slaves)."""
    name = os.path.basename(os.path.realpath(dev))
    if os.path.exists(f"/sys/block/{name}"):
        slaves = glob.glob(f"/sys/block/{name}/slaves/*")
        if slaves:
            return _parent_disk("/dev/" + os.path.basename(slaves[0]))
        return name
    for blk in glob.glob(f"/sys/block/*/{name}"):
        return blk.split("/")[3]
    return name


# Sensores de CPU conhecidos, na ordem de preferência (Intel, AMD, ARM/genéricos)
_CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "cpu-thermal", "soc_thermal",
                "x86_pkg_temp", "acpitz")
_CPU_LABELS = ("package id 0", "tctl", "tdie", "cpu", "")


def cpu_temperature() -> float | None:
    """Temperatura da CPU em °C (pacote/Tctl), lida dos sensores do kernel (hwmon)."""
    try:
        temps = psutil.sensors_temperatures() or {}
    except (AttributeError, OSError):
        temps = {}
    for chip in _CPU_SENSORS:
        entries = temps.get(chip)
        if not entries:
            continue
        for want in _CPU_LABELS:
            for e in entries:
                if (e.label or "").lower().startswith(want) and e.current and 0 < e.current < 150:
                    return float(e.current)
    # Zonas térmicas genéricas (/sys/class/thermal), comuns em notebooks e ARM
    for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        kind = read_file(f"{zone}/type").lower()
        if any(k in kind for k in ("x86_pkg", "cpu", "soc", "acpitz")):
            t = read_file(f"{zone}/temp")
            if t.lstrip("-").isdigit() and 0 < int(t) / 1000 < 150:
                return int(t) / 1000
    return None


class Sampler:
    def __init__(self) -> None:
        self.desktop = DesktopIndex()
        self.netp = NetPerProcess()
        self.gpus = gpumod.discover()
        self.nvsmi = gpumod.NvidiaSmi()
        self.drm = gpumod.DrmClients()
        self.cpu = cpu_static()
        self.disk_info = {n: disk_static(n) for n in whole_disks()}
        self._disk_meta_t = 0.0
        self.prev_t = 0.0
        self.prev_io: dict[int, tuple[float, int]] = {}
        self.prev_disk: dict = {}
        self.prev_net: dict = {}
        self.cache: dict[tuple, tuple] = {}
        self.static: dict[int, tuple] = {}     # pid -> (create_time, campos fixos)   # (pid, create_time) -> (cgroup, app_id)
        self.show_kernel = True
        self.gpu_per_process = True
        self.net_per_process = True
        self.proc_extras = True        # a janela desliga quando nenhuma aba de processos está visível
        psutil.cpu_percent(percpu=True)
        self.users: dict[int, str] = {}

    # ------------------------------------------------------------ processos
    def _cgroup(self, pid: int) -> str:
        txt = read_file(f"/proc/{pid}/cgroup")
        for line in txt.splitlines():
            if line.startswith("0::"):
                return line[3:]
        return txt.splitlines()[0].split(":", 2)[-1] if txt else ""

    def _collect_procs(self, dt: float) -> dict[int, Proc]:
        procs: dict[int, Proc] = {}
        alive_keys = set()
        static = self.static
        new_static = {}
        for p in psutil.process_iter():
            try:
                with p.oneshot():
                    i = p.as_dict(_DYN, ad_value=None)
                    st = static.get(i["pid"])
                    if st is None or st[0] != i["create_time"]:
                        st = (i["create_time"], p.as_dict(_STATIC, ad_value=None))
            except psutil.NoSuchProcess:
                continue
            new_static[i["pid"]] = st
            i.update(st[1])
            pid = i["pid"]
            if pid == 0:
                continue
            mi = i["memory_info"]
            ct = i["cpu_times"]
            io = i["io_counters"]
            uids = i["uids"]
            uid = uids.real if uids else -1
            kernel = (pid == 2 or i["ppid"] == 2) and not i["exe"]
            if kernel and not self.show_kernel:
                continue
            rb = io.read_bytes if io else None
            wb = io.write_bytes if io else None
            rate = None
            if io is not None:
                tot = rb + wb
                prev = self.prev_io.get(pid)
                if prev and prev[0] == i["create_time"] and dt > 0:
                    rate = max(0.0, (tot - prev[1]) / dt)
                else:
                    rate = 0.0
                self.prev_io[pid] = (i["create_time"], tot)
            key = (pid, i["create_time"])
            alive_keys.add(key)
            user = i["username"]
            if user is None and uid >= 0:
                user = self._user(uid)
            pr = Proc(
                pid=pid, ppid=i["ppid"] or 0, name=i["name"] or "?", exe=i["exe"] or "",
                cmdline=i["cmdline"] or [], user=user or "?", uid=uid,
                status=i["status"] or "?", cpu=(i["cpu_percent"] or 0.0) / NCPU,
                mem=max(0, mi.rss - mi.shared) if mi else 0, rss=mi.rss if mi else 0,
                vms=mi.vms if mi else 0, shared=mi.shared if mi else 0,
                threads=i["num_threads"] or 0, nice=i["nice"] if i["nice"] is not None else 0,
                create_time=i["create_time"] or 0, cpu_time=(ct.user + ct.system) if ct else 0.0,
                read_bytes=rb, write_bytes=wb, disk_rate=rate, kernel=kernel)
            if not kernel:
                c = self.cache.get(key)
                if c is None:
                    cg = self._cgroup(pid)
                    e = None
                    if uid == MY_UID:
                        e = self.desktop.match_process(pr.name, pr.exe, pr.cmdline, cg)
                    app_id = e.id if e else ""
                    if pid == os.getpid() and not app_id:
                        app_id = "__taskscope__"           # o próprio TaskScope aparece em Aplicativos
                    c = (cg, app_id)
                    self.cache[key] = c
                pr.cgroup, pr.app_id = c
            procs[pid] = pr
        self.static = new_static
        # Limpa caches de processos que terminaram.
        self.cache = {k: v for k, v in self.cache.items() if k in alive_keys}
        live = set(procs)
        self.prev_io = {k: v for k, v in self.prev_io.items() if k in live}
        return procs

    def _user(self, uid: int) -> str:
        if uid not in self.users:
            try:
                self.users[uid] = pwd.getpwuid(uid).pw_name
            except KeyError:
                self.users[uid] = str(uid)
        return self.users[uid]

    def _group_apps(self, procs: dict[int, Proc]) -> list[AppGroup]:
        memo: dict[int, int] = {}

        def root(pid: int, depth: int = 0) -> int:
            if pid in memo:
                return memo[pid]
            p = procs.get(pid)
            if p is None or p.uid != MY_UID or p.kernel or depth > 200:
                return 0
            parent_root = root(p.ppid, depth + 1) if p.ppid in procs else 0
            parent_app = procs[parent_root].app_id if parent_root else ""
            if p.app_id and p.app_id != parent_app:
                r = pid
            elif p.app_id and p.app_id == parent_app:
                r = parent_root
            else:
                r = parent_root
            memo[pid] = r
            return r

        groups: dict[int, AppGroup] = {}
        for pid in procs:
            r = root(pid)
            p = procs[pid]
            p.app_root = r
            if r:
                g = groups.get(r)
                if g is None:
                    e = self.desktop.entries.get(procs[r].app_id)
                    own = procs[r].app_id == "__taskscope__"
                    g = groups[r] = AppGroup(root=r, app_id=procs[r].app_id,
                                             name="TaskScope" if own else (e.name if e else procs[r].name),
                                             icon="__taskscope__" if own else (e.icon if e else ""))
                g.pids.append(pid)
                if p.app_id != procs[r].app_id:
                    p.app_id = procs[r].app_id
        return list(groups.values())

    # ------------------------------------------------------------ sistema
    def _disks(self, dt: float) -> list[DiskStat]:
        now = time.monotonic()
        if now - self._disk_meta_t > 10:          # recalcula montagens/discos a cada 10 s
            self._disk_meta_t = now
            names = whole_disks()
            for n in names:
                if n not in self.disk_info:
                    self.disk_info[n] = disk_static(n)
            for n in list(self.disk_info):
                if n not in names:
                    del self.disk_info[n]
            for d in self.disk_info.values():
                d.mounts, d.system, d.swap, d.formatted = [], False, False, 0
            try:
                parts = psutil.disk_partitions(all=False)
            except Exception:
                parts = []
            seen_dev = set()
            for part in parts:
                if not part.device.startswith("/dev/"):
                    continue
                pd = _parent_disk(part.device)
                d = self.disk_info.get(pd)
                if not d:
                    continue
                d.mounts.append(part.mountpoint)
                if part.mountpoint == "/":
                    d.system = True
                if part.device not in seen_dev:
                    seen_dev.add(part.device)
                    try:
                        d.formatted += psutil.disk_usage(part.mountpoint).total
                    except OSError:
                        pass
            for line in read_file("/proc/swaps").splitlines()[1:]:
                dev = line.split()[0]
                if dev.startswith("/dev/"):
                    d = self.disk_info.get(_parent_disk(dev))
                    if d:
                        d.swap = True
        try:
            io = psutil.disk_io_counters(perdisk=True) or {}
        except Exception:
            io = {}
        out = []
        for name, d in self.disk_info.items():
            c = io.get(name)
            prev = self.prev_disk.get(name)
            if c and prev and dt > 0:
                d.read_rate = max(0, c.read_bytes - prev.read_bytes) / dt
                d.write_rate = max(0, c.write_bytes - prev.write_bytes) / dt
                busy = getattr(c, "busy_time", 0) - getattr(prev, "busy_time", 0)
                d.active = min(100.0, max(0.0, busy / (dt * 1000) * 100))
                ops = (c.read_count - prev.read_count) + (c.write_count - prev.write_count)
                tms = (c.read_time - prev.read_time) + (c.write_time - prev.write_time)
                d.resp_ms = tms / ops if ops > 0 else 0.0
            if c:
                self.prev_disk[name] = c
            out.append(d)
        return out

    def _nets(self, dt: float) -> list[NetStat]:
        try:
            io = psutil.net_io_counters(pernic=True)
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()
        except Exception:
            return []
        wireless = {}
        for line in read_file("/proc/net/wireless").splitlines()[2:]:
            parts = line.split()
            if len(parts) > 2:
                try:
                    wireless[parts[0].rstrip(":")] = int(float(parts[2].rstrip(".")) * 100 / 70)
                except ValueError:
                    pass
        out = []
        for name, c in io.items():
            if name == "lo" or name.startswith("veth"):
                continue
            st = stats.get(name)
            base = f"/sys/class/net/{name}"
            physical = os.path.exists(f"{base}/device")
            if not physical and not (st and st.isup):
                continue
            n = NetStat(name=name)
            if os.path.exists(f"{base}/wireless") or name in wireless:
                n.kind = "Wi-Fi"
                n.signal = min(100, wireless.get(name)) if name in wireless else None
            elif not physical:
                n.kind = "VPN" if name.startswith(("tun", "wg", "tap", "ppp")) else "Virtual"
            n.up = bool(st and st.isup)
            n.speed_mbps = st.speed if st else 0
            for a in addrs.get(name, []):
                if a.family.name == "AF_INET" and not n.ipv4:
                    n.ipv4 = a.address
                elif a.family.name == "AF_INET6" and not n.ipv6:
                    n.ipv6 = a.address.split("%")[0]
                elif a.family.name == "AF_PACKET":
                    n.mac = a.address
            prev = self.prev_net.get(name)
            if prev and dt > 0:
                n.sent_rate = max(0, c.bytes_sent - prev.bytes_sent) / dt
                n.recv_rate = max(0, c.bytes_recv - prev.bytes_recv) / dt
            n.total_sent, n.total_recv = c.bytes_sent, c.bytes_recv
            self.prev_net[name] = c
            out.append(n)
        order = {"Ethernet": 0, "Wi-Fi": 1, "VPN": 2, "Virtual": 3}
        out.sort(key=lambda x: (order.get(x.kind, 9), x.name))
        return out

    def _gpus(self, per_pdev: dict[str, float]) -> list[GpuStat]:
        self.nvsmi.sample()
        out = []
        for idx, g in enumerate(self.gpus):
            g.sample()
            if g.driver == "nvidia":
                self.nvsmi.apply(g)
            util = g.util
            if util is None and g.pci in per_pdev:
                util = per_pdev[g.pci]                 # Intel: soma dos clientes DRM
            out.append(GpuStat(index=idx, name=g.name, util=util, vram_used=g.vram_used,
                               vram_total=g.vram_total, shared_used=g.gtt_used,
                               shared_total=g.gtt_total, temp=g.temp, freq_mhz=g.freq_mhz,
                               power_w=g.power_w, driver=g.driver, driver_version=g.driver_version,
                               pci=g.pci))
        return out

    # ------------------------------------------------------------ amostra
    def sample(self) -> Snapshot:
        now = time.monotonic()
        dt = now - self.prev_t if self.prev_t else 0.0
        self.prev_t = now
        procs = self._collect_procs(dt)
        apps = self._group_apps(procs)
        extras = self.proc_extras
        if self.net_per_process and extras:
            for pid, rate in self.netp.sample().items():
                if pid in procs:
                    procs[pid].net_rate = rate
        per_pdev: dict[str, float] = {}
        if self.gpu_per_process and self.gpus and extras:
            util, gmem, per_pdev = self.drm.sample(
                [pid for pid, p in procs.items() if not p.kernel])
            for pid, u in util.items():
                if pid in procs:
                    procs[pid].gpu = u
            for pid, m in gmem.items():
                if pid in procs:
                    procs[pid].gpu_mem = m
        for pid, m in self.nvsmi.proc_mem.items():
            if pid in procs:
                procs[pid].gpu_mem = max(procs[pid].gpu_mem, m)
        cores = psutil.cpu_percent(percpu=True)
        try:
            f = psutil.cpu_freq()
            freq = f.current if f else 0
        except Exception:
            freq = 0
        disks = self._disks(dt)
        nets = self._nets(dt)
        gpus = self._gpus(per_pdev)
        handles = read_file("/proc/sys/fs/file-nr").split()
        gutil = [g.util for g in gpus if g.util is not None]
        return Snapshot(
            t=time.time(), dt=dt, procs=procs, apps=apps,
            cpu_total=sum(cores) / len(cores) if cores else 0.0, cpu_cores=cores, cpu_freq=freq,
            mem=psutil.virtual_memory(), swap=psutil.swap_memory(), meminfo=_meminfo(),
            disks=disks, nets=nets, gpus=gpus, n_procs=len(procs),
            n_threads=sum(p.threads for p in procs.values()),
            n_handles=int(handles[0]) if handles and handles[0].isdigit() else 0,
            uptime=time.time() - psutil.boot_time(),
            disk_total_rate=sum(d.read_rate + d.write_rate for d in disks),
            net_total_rate=sum(n.sent_rate + n.recv_rate for n in nets if n.kind != "Virtual"),
            gpu_max=max(gutil) if gutil else None,
            cpu_temp=cpu_temperature())
