"""Gera as capturas de docs/screenshots/ (README do GitHub).

Uso:  python3 tools/github_shots.py docs/screenshots

Roda em modo offscreen, com GPU, temperatura da CPU, serviços e sessão SIMULADOS (para funcionar
até numa máquina sem esses recursos). Os apps de demonstração (firefox, dolphin...) eram processos
falsos criados em /tmp/demo/bin; ajuste HIDE/REAL abaixo ao seu ambiente, ou rode com seus apps reais.
"""
import os as _o; _o.environ.setdefault("TASKSCOPE_NO_ANIM", "1"); _o.environ.setdefault("TASKSCOPE_NO_UPDATE", "1")
import sys, time, os, math, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PATH"] = "/tmp/demo/bin:" + os.environ["PATH"]
from PySide6.QtCore import QCoreApplication, QPoint, QSettings
from PySide6.QtWidgets import QApplication
QCoreApplication.setOrganizationName("TSGitHub"); QCoreApplication.setApplicationName("TSGitHub")
QSettings().clear()
app = QApplication([]); app.setStyle("Fusion")
from taskscope.core import collector, services as S, users as U
state = {"t": 0}
collector.cpu_temperature = lambda: 49 + 5 * math.sin(state["t"] / 3)
class FakeGpu:
    card = "card0"; pci = "0000:03:00.0"; vendor = "AMD"; driver = "amdgpu"; name = "AMD Radeon RX 6600"
    driver_version = ""; util = 0.0; vram_used = 0; vram_total = 8 * 1024**3; gtt_used = 0
    gtt_total = 4 * 1024**3; temp = 53.0; freq_mhz = 0; power_w = 0
    def sample(self):
        state["t"] += 1; t = state["t"]
        self.util = max(0, 38 + 28 * math.sin(t / 2.3)); self.temp = 56 + 7 * math.sin(t / 4)
        self.vram_used = int((2.1 + 0.4 * math.sin(t / 5)) * 1024**3); self.gtt_used = 320 * 1024**2
        self.freq_mhz = 2100 + 350 * math.sin(t / 3); self.power_w = 70 + 35 * math.sin(t / 2.3)
svc = [("NetworkManager.service", "Network Manager", "running", "enabled", 612),
       ("bluetooth.service", "Bluetooth service", "running", "enabled", 640),
       ("cups.service", "CUPS Scheduler", "running", "enabled", 702),
       ("sshd.service", "OpenSSH Daemon", "dead", "disabled", 0),
       ("systemd-journald.service", "Journal Service", "running", "static", 288),
       ("systemd-logind.service", "User Login Management", "running", "static", 598),
       ("systemd-timesyncd.service", "Network Time Synchronization", "running", "enabled", 560),
       ("systemd-udevd.service", "Rule-based Manager for Device Events and Files", "running", "static", 301),
       ("sddm.service", "Simple Desktop Display Manager", "running", "enabled", 815),
       ("power-profiles-daemon.service", "Power Profiles daemon", "running", "enabled", 655),
       ("docker.service", "Docker Application Container Engine", "dead", "disabled", 0),
       ("upower.service", "Daemon for power management", "running", "static", 1102),
       ("polkit.service", "Authorization Manager", "running", "static", 633),
       ("reflector.service", "Refresh Pacman mirrorlist with Reflector", "dead", "disabled", 0),
       ("avahi-daemon.service", "Avahi mDNS/DNS-SD Stack", "running", "enabled", 611),
       ("fstrim.service", "Discard unused blocks on filesystems", "exited", "static", 0)]
def fake_services(user=False):
    out = [S.Service(name=n, description=d, load="loaded",
                     active="active" if sub in ("running", "exited") else "inactive",
                     sub=sub, enabled=en, pid=pid) for n, d, sub, en, pid in svc]
    return sorted(out, key=lambda s: s.name.lower()), ""
S.list_services = fake_services
import taskscope.ui.tab_others as TO
TO.S.list_services = fake_services
U.list_sessions = lambda: [U.Session(id="2", user="root", uid=0, seat="seat0", tty="tty2", kind="wayland",
                                     state="active", remote=False, since=0)]
# Demonstração: esconde processos internos do ambiente de captura e usa caminhos realistas
HIDE = {"claude", "environment-manager", "process_api", "rclone-filestore", "8", "tail", "timeout",
        "sh", "curl", "bash", "sleep", "grep", "9", "load.py"}
REAL = {"firefox": ("/usr/lib/firefox/firefox", ["/usr/lib/firefox/firefox"]),
        "dolphin": ("/usr/bin/dolphin", ["/usr/bin/dolphin"]),
        "konsole": ("/usr/bin/konsole", ["/usr/bin/konsole"]),
        "vlc": ("/usr/bin/vlc", ["/usr/bin/vlc", "--started-from-file"]),
        "pipewire": ("/usr/bin/pipewire", ["/usr/bin/pipewire"]),
        "wireplumber": ("/usr/bin/wireplumber", ["/usr/bin/wireplumber"]),
        "kded6": ("/usr/bin/kded6", ["/usr/bin/kded6"]),
        "plasmashell": ("/usr/bin/plasmashell", ["/usr/bin/plasmashell", "--no-respawn"]),
        "kwin_wayland": ("/usr/bin/kwin_wayland", ["/usr/bin/kwin_wayland", "--wayland-fd", "7"]),
        "xdg-desktop-portal": ("/usr/lib/xdg-desktop-portal", ["/usr/lib/xdg-desktop-portal"]),
        "baloo_file": ("/usr/lib/baloo_file", ["/usr/lib/baloo_file"])}
_orig_collect = collector.Sampler._collect_procs
def _collect(self, dt):
    procs = _orig_collect(self, dt)
    for pid in [p for p, pr in procs.items() if pr.name in HIDE]:
        del procs[pid]
    for pr in procs.values():
        if pr.name in REAL:
            pr.exe, pr.cmdline = REAL[pr.name][0], list(REAL[pr.name][1])
        elif pr.name == "python3":           # o próprio TaskScope (rodando via Python na captura)
            pr.name, pr.exe, pr.cmdline = "taskscope", "/opt/TaskScope/taskscope", ["/opt/TaskScope/taskscope"]
    return procs
collector.Sampler._collect_procs = _collect
from taskscope.ui import icons, theme
from taskscope.ui.window import MainWindow
from taskscope.ui.common import process_menu
icons.setup_icon_theme(); theme.install(app, os.environ.get("TASKSCOPE_THEME", "dark"), 10)
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
w = MainWindow(); w.sampler.gpus = [FakeGpu()]; w.resize(1440, 860); w.show()
def tick(n=1, dt=.4):
    for _ in range(n):
        w.on_snapshot(w.sampler.sample()); app.processEvents(); time.sleep(dt)
traffic = subprocess.Popen("for i in $(seq 1 40); do curl -s -o /dev/null https://github.com; sleep 0.5; done",
                           shell=True)
w.show_page(1); tick(30, .45)          # enche os gráficos
w.show_page(0); w.processes.side_btn.setChecked(False); tick(2)
v = w.processes.view
ff = [a for a in w.last.apps if a.name == "Firefox"][0]
v.select_key(f"a{ff.root}"); tick(1)
w.grab().save(f"{out}/01-processos.png")
w.processes.side_btn.setChecked(True); tick(2)
w.grab().save(f"{out}/02-processos-painel-detalhes.png")
m = process_menu(w, ff.pids, ff.root, "Firefox", True)
m.popup(QPoint(0, 0)); app.processEvents(); time.sleep(.2); app.processEvents()
m.grab().save(f"{out}/03-menu-botao-direito.png"); m.close()
w.processes.side_btn.setChecked(False)
perf = w.performance
w.show_page(1); tick(1)
for key, name in (("cpu", "04-desempenho-cpu"), ("mem", "05-desempenho-memoria"),
                  ("gpu:0", "06-desempenho-gpu"), ("net:eth0", "07-desempenho-rede")):
    perf.list.setCurrentRow(perf.order.index(key)); app.processEvents()
    w.grab().save(f"{out}/{name}.png")
perf.list.setCurrentRow(0); perf.cpu_toggle.setChecked(True); app.processEvents()
w.grab().save(f"{out}/08-desempenho-cpu-por-nucleo.png"); perf.cpu_overall.setChecked(True)
w.show_page(4); tick(2)
w.details.view.select_key(f"d{ff.root}"); tick(1)
w.grab().save(f"{out}/09-detalhes.png")
w.show_page(2); tick(1); w.grab().save(f"{out}/10-inicializacao.png")
w.show_page(3); tick(2); w.users.view.expandAll(); tick(1); w.grab().save(f"{out}/11-usuarios.png")
w.show_page(5); time.sleep(1); tick(2); w.grab().save(f"{out}/12-servicos.png")
w.show_page(6); tick(1); w.grab().save(f"{out}/13-configuracoes.png")
traffic.kill(); w.close(); print("ok", sorted(os.listdir(out)))
