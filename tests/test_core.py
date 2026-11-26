"""Testes do backend (rodam sem systemd, sem GPU e sem root)."""
import os
import signal
import subprocess
import sys
import time

import psutil
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from taskscope.core import actions as A
from taskscope.core import desktop, netproc, services, startup
from taskscope.core.collector import Sampler


@pytest.fixture
def child():
    p = subprocess.Popen([sys.executable, "-c", "import time\nwhile True: time.sleep(0.1)"])
    time.sleep(0.2)
    yield p.pid
    p.kill()
    p.wait()


def test_sampler_basic():
    s = Sampler()
    s.sample()
    time.sleep(0.3)
    snap = s.sample()
    assert snap.n_procs > 5
    assert 0 <= snap.cpu_total <= 100
    assert snap.mem.total > 0
    assert os.getpid() in snap.procs
    me = snap.procs[os.getpid()]
    assert me.mem > 0 and me.threads >= 1


def test_suspend_resume_nice_affinity_end(child):
    def wait_status(pred):
        for _ in range(40):                       # até 2 s: a troca de estado não é instantânea
            if pred(psutil.Process(child).status()):
                return True
            time.sleep(0.05)
        return False
    assert A.suspend([child]) == []
    assert wait_status(lambda st: st == psutil.STATUS_STOPPED)
    assert A.resume([child]) == []
    assert wait_status(lambda st: st != psutil.STATUS_STOPPED)
    assert A.set_nice([child], 5) == []
    assert psutil.Process(child).nice() == 5
    assert A.set_affinity([child], [0]) == []
    assert psutil.Process(child).cpu_affinity() == [0]
    assert A.efficiency([child], True) == []
    assert A.is_efficiency(child)
    assert A.end_task([child]) == []
    psutil.Process(child).wait(3)
    assert not psutil.pid_exists(child) or psutil.Process(child).status() == psutil.STATUS_ZOMBIE


def test_end_tree():
    p = subprocess.Popen(["sh", "-c", "sleep 30 & sleep 30 & wait"])
    time.sleep(0.3)
    kids = psutil.Process(p.pid).children(recursive=True)
    assert len(kids) == 2
    assert A.end_tree(p.pid, force=True) == []
    p.wait(3)
    time.sleep(0.2)
    assert all(not k.is_running() or k.status() == psutil.STATUS_ZOMBIE for k in kids)


def test_protect_pid1():
    assert A.end_task([1]) != []


def test_priority_labels():
    assert A.priority_label(0) == "Normal"
    assert A.priority_label(19) == "Baixa"
    assert A.priority_label(-10) == "Alta"
    assert A.priority_label(5) == "Abaixo do normal"


def test_parse_ss():
    text = ('ESTAB 0 0 192.168.0.2:5000 1.1.1.1:443 users:(("firefox",pid=1234,fd=9))\n'
            '\t cubic bytes_sent:1000 bytes_acked:1001 bytes_received:5000 segs_out:8\n'
            'ESTAB 0 0 192.168.0.2:5001 1.1.1.1:443 users:(("curl",pid=99,fd=3))\n'
            '\t cubic bytes_acked:10 bytes_received:20\n')
    out = netproc.parse_ss(text)
    assert out["192.168.0.2:5000 1.1.1.1:443"] == ([1234], 1001, 5000)
    assert out["192.168.0.2:5001 1.1.1.1:443"] == ([99], 10, 20)


def test_services_parse():
    units = '[{"unit":"sshd.service","load":"loaded","active":"active","sub":"running","description":"OpenSSH"},' \
            '{"unit":"foo.socket","load":"loaded","active":"active","sub":"listening","description":"x"}]'
    files = '[{"unit_file":"sshd.service","state":"enabled"},{"unit_file":"cups.service","state":"disabled"},' \
            '{"unit_file":"getty@.service","state":"enabled"}]'
    svcs = services.parse_units_json(units, files)
    assert set(svcs) == {"sshd.service", "cups.service"}
    assert svcs["sshd.service"].startup_label == "Automático"
    assert svcs["sshd.service"].status_label == "Em execução"
    assert svcs["cups.service"].status_label == "Parado"
    show = "Id=sshd.service\nMainPID=812\n\nId=cups.service\nMainPID=0\n"
    assert services.parse_show(show)["sshd.service"]["MainPID"] == "812"


def test_desktop_exec_and_cgroup(tmp_path, monkeypatch):
    assert desktop.exec_binary("env FOO=1 /usr/bin/gimp-2.10 %U") == "gimp-2.10"
    assert desktop.exec_binary("/usr/bin/flatpak run --branch=stable org.mozilla.firefox @@u %u @@") \
        == "org.mozilla.firefox"
    apps = tmp_path / "applications"
    apps.mkdir()
    (apps / "org.kde.dolphin.desktop").write_text("[Desktop Entry]\nType=Application\nName=Dolphin\n"
                                                  "Exec=dolphin %u\nIcon=system-file-manager\n")
    monkeypatch.setattr(desktop, "data_dirs", lambda: [str(tmp_path)])
    idx = desktop.DesktopIndex()
    e = idx.match_cgroup("/user.slice/user-1000.slice/user@1000.service/app.slice/"
                         "app-org.kde.dolphin@8a1c2.service")
    assert e and e.name == "Dolphin"
    e = idx.match_cgroup("/user.slice/user-1000.slice/user@1000.service/app.slice/"
                         "app-gnome-org.kde.dolphin-4321.scope")
    assert e and e.name == "Dolphin"
    assert idx.match_process("dolphin", "/usr/bin/dolphin", ["dolphin"], "").name == "Dolphin"


def test_startup_toggle(tmp_path, monkeypatch):
    sysdir = tmp_path / "xdg" / "autostart"
    sysdir.mkdir(parents=True)
    udir = tmp_path / "user"
    (sysdir / "applet.desktop").write_text("[Desktop Entry]\nType=Application\nName=Applet\nExec=applet\n")
    monkeypatch.setattr(startup, "SYSTEM_DIRS", [str(sysdir)])
    monkeypatch.setattr(startup, "USER_DIR", str(udir))
    items = startup.list_items()
    assert len(items) == 1 and items[0].enabled and items[0].scope == "Sistema"
    startup.set_enabled(items[0], False)
    items = startup.list_items()
    assert not items[0].enabled
    assert (sysdir / "applet.desktop").read_text().count("Hidden") == 0   # sistema intocado
    startup.set_enabled(items[0], True)
    assert startup.list_items()[0].enabled
    startup.add_item("Meu App", "/usr/bin/meuapp --x")
    names = [i.name for i in startup.list_items()]
    assert "Meu App" in names
    mine = [i for i in startup.list_items() if i.name == "Meu App"][0]
    assert startup.remove_item(mine)
    assert "Meu App" not in [i.name for i in startup.list_items()]


def test_drm_fdinfo(monkeypatch):
    from taskscope.core import gpu
    state = {"ns": 1_000_000_000}

    def fdinfo(_path, default=""):
        return ("pos: 0\ndrm-driver: amdgpu\ndrm-pdev: 0000:03:00.0\ndrm-client-id: 7\n"
                f"drm-engine-gfx: {state['ns']} ns\ndrm-memory-vram: 2048 KiB\n")
    monkeypatch.setattr(gpu.os, "listdir", lambda p: ["5"])
    monkeypatch.setattr(gpu.os, "readlink", lambda p: "/dev/dri/renderD128")
    monkeypatch.setattr(gpu, "read_file", fdinfo)
    monkeypatch.setattr(gpu.time, "monotonic", lambda: state["t"])
    d = gpu.DrmClients()
    state["t"] = 10.0
    d.sample([42])
    state["t"], state["ns"] = 11.0, state["ns"] + 250_000_000      # 25% de 1 s
    util, mem, per = d.sample([42])
    assert abs(util[42] - 25.0) < 0.01
    assert mem[42] == 2048 * 1024
    assert abs(per["0000:03:00.0"] - 25.0) < 0.01


def test_cpu_temperature(monkeypatch):
    from collections import namedtuple
    from taskscope.core import collector
    T = namedtuple("T", "label current high critical")
    monkeypatch.setattr(collector.psutil, "sensors_temperatures", lambda: {
        "acpitz": [T("", 30.0, None, None)],
        "coretemp": [T("Core 0", 50.0, 80, 100), T("Package id 0", 52.0, 80, 100)]})
    assert collector.cpu_temperature() == 52.0
    monkeypatch.setattr(collector.psutil, "sensors_temperatures", lambda: {
        "k10temp": [T("Tctl", 61.5, None, None), T("Tccd1", 55.0, None, None)]})
    assert collector.cpu_temperature() == 61.5
    monkeypatch.setattr(collector.psutil, "sensors_temperatures", lambda: {})
    monkeypatch.setattr(collector.glob, "glob", lambda p: [])
    assert collector.cpu_temperature() is None


def test_diagnostics_report(monkeypatch):
    from taskscope.core import diagnostics as D
    monkeypatch.setattr(D, "distro_family", lambda: ("arch", "Arch Linux"))
    real_which = D.shutil.which
    monkeypatch.setattr(D.shutil, "which", lambda c: None if c in ("ss", "gcore") else real_which(c) or "/x")
    rep = D.run_diagnostics(None, "9.9")
    names = {d.name: d for d in rep.deps}
    assert not names["ss"].ok and names["ss"].package == "iproute2"
    assert not names["gcore"].ok and names["gcore"].level == D.OPCIONAL
    cmd = rep.install_command()
    assert cmd.startswith("sudo pacman -S --needed") and "iproute2" in cmd and "gdb" in cmd
    assert rep.severity in ("warn", "error")
    txt = rep.as_text()
    assert "TaskScope — Diagnóstico" in txt and "Arch Linux" in txt and "FALTA" in txt


def test_distro_family(monkeypatch):
    from taskscope.core import diagnostics as D
    for content, fam in (('ID=arch\nPRETTY_NAME="Arch Linux"', "arch"),
                         ('ID=linuxmint\nID_LIKE="ubuntu debian"', "debian"),
                         ('ID=fedora', "fedora"), ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"', "suse")):
        monkeypatch.setattr(D, "read_file", lambda p, default="", c=content: c)
        assert D.distro_family()[0] == fam
