"""Diagnóstico: o que o TaskScope encontrou no sistema, o que falta e como instalar (sem Qt)."""
from __future__ import annotations

import glob
import os
import shlex
import platform
import shutil
from dataclasses import dataclass, field

import psutil

from .util import read_file

ESSENCIAL, RECOMENDADO, OPCIONAL = "Essencial", "Recomendado", "Opcional"

# Pacote de cada item por família de distro
_PKG = {
    "systemctl": {"arch": "systemd", "debian": "systemd", "fedora": "systemd", "suse": "systemd"},
    "loginctl": {"arch": "systemd", "debian": "systemd", "fedora": "systemd", "suse": "systemd"},
    "pkexec": {"arch": "polkit", "debian": "pkexec", "fedora": "polkit", "suse": "polkit"},
    "ss": {"arch": "iproute2", "debian": "iproute2", "fedora": "iproute", "suse": "iproute2"},
    "renice": {"arch": "util-linux", "debian": "util-linux", "fedora": "util-linux", "suse": "util-linux"},
    "taskset": {"arch": "util-linux", "debian": "util-linux", "fedora": "util-linux", "suse": "util-linux"},
    "ionice": {"arch": "util-linux", "debian": "util-linux", "fedora": "util-linux", "suse": "util-linux"},
    "chrt": {"arch": "util-linux", "debian": "util-linux", "fedora": "util-linux", "suse": "util-linux"},
    "xdg-open": {"arch": "xdg-utils", "debian": "xdg-utils", "fedora": "xdg-utils", "suse": "xdg-utils"},
    "gcore": {"arch": "gdb", "debian": "gdb", "fedora": "gdb", "suse": "gdb"},
    "nvidia-smi": {"arch": "nvidia-utils", "debian": "nvidia-smi", "fedora": "xorg-x11-drv-nvidia-cuda",
                   "suse": "nvidia-compute-utils-G06"},
    "polkit-agent": {"arch": "polkit-kde-agent", "debian": "polkit-kde-agent-1", "fedora": "polkit-kde",
                     "suse": "polkit-kde-agent-6"},
}

_INSTALL = {"arch": "sudo pacman -S --needed", "debian": "sudo apt install", "fedora": "sudo dnf install",
            "suse": "sudo zypper install"}

_POLKIT_AGENTS = ("polkit-kde-authentication-agent-1", "polkit-kde-auth", "polkit-gnome-authentication-agent-1",
                  "polkit-gnome-au", "lxpolkit", "mate-polkit", "polkit-mate-authentication-agent-1",
                  "xfce-polkit", "hyprpolkitagent", "polkit-agent-helper", "gnome-shell", "lxqt-policykit-agent",
                  "lxqt-policykit", "cosmic-osd", "polkit-kde-authentication-agent")


@dataclass
class Dep:
    name: str                # comando / item
    purpose: str
    level: str
    ok: bool
    package: str = ""
    note: str = ""


@dataclass
class Report:
    system: list = field(default_factory=list)      # [(chave, valor)]
    deps: list = field(default_factory=list)        # [Dep]
    hardware: list = field(default_factory=list)    # [(item, ok, texto)]
    distro: str = "arch"
    distro_name: str = "Linux"

    @property
    def manager(self) -> str:
        return {"arch": "pacman", "debian": "apt", "fedora": "dnf", "suse": "zypper"}.get(self.distro, "pacman")

    @property
    def packages(self) -> list:
        out = []
        for d in self.missing:
            if d.package and d.package not in out:
                out.append(d.package)
        return out

    def install_script(self) -> str:
        """Comando (para rodar como root) que instala os pacotes que faltam, sem perguntas."""
        pk = " ".join(shlex.quote(p) for p in self.packages)
        if not pk:
            return ""
        return {
            "arch": f"pacman -S --needed --noconfirm {pk}",
            "debian": f"DEBIAN_FRONTEND=noninteractive apt-get update && "
                      f"DEBIAN_FRONTEND=noninteractive apt-get install -y {pk}",
            "fedora": f"dnf install -y {pk}",
            "suse": f"zypper --non-interactive install {pk}",
        }.get(self.distro, f"pacman -S --needed --noconfirm {pk}")

    def gui_auth_available(self) -> bool:
        """pkexec + agente polkit em execução = dá para pedir a senha numa janela."""
        names = {d.name: d.ok for d in self.deps}
        return bool(shutil.which("pkexec")) and names.get("agente polkit", False)

    @property
    def missing(self) -> list:
        return [d for d in self.deps if not d.ok]

    @property
    def severity(self) -> str:
        """'' (tudo certo), 'warn' (falta recomendado/opcional) ou 'error' (falta essencial)."""
        miss = [d for d in self.missing if d.level != OPCIONAL]
        if any(d.level == ESSENCIAL for d in miss):
            return "error"
        return "warn" if miss else ""

    @property
    def problems(self) -> int:
        return len([d for d in self.missing if d.level != OPCIONAL])

    def install_command(self) -> str:
        pkgs = []
        for d in self.missing:
            if d.package and d.package not in pkgs:
                pkgs.append(d.package)
        return f"{_INSTALL.get(self.distro, _INSTALL['arch'])} {' '.join(pkgs)}" if pkgs else ""

    def as_text(self) -> str:
        lines = ["== TaskScope — Diagnóstico ==", "", "[Sistema]"]
        lines += [f"  {k}: {v}" for k, v in self.system]
        lines += ["", "[Dependências]"]
        for d in self.deps:
            lines.append(f"  {'OK ' if d.ok else 'FALTA'}  {d.name:<14} {d.level:<12} {d.purpose}"
                         + (f"  (pacote: {d.package})" if not d.ok and d.package else "")
                         + (f"  — {d.note}" if d.note else ""))
        lines += ["", "[Sensores e hardware]"]
        lines += [f"  {'OK ' if ok else '—  '}  {k}: {v}" for k, ok, v in self.hardware]
        cmd = self.install_command()
        if cmd:
            lines += ["", "[Para instalar o que falta]", f"  {cmd}"]
        return "\n".join(lines)


TERMINALS = [("konsole", ["konsole", "-e"]), ("gnome-terminal", ["gnome-terminal", "--"]),
             ("kgx", ["kgx", "--"]), ("kitty", ["kitty"]), ("alacritty", ["alacritty", "-e"]),
             ("wezterm", ["wezterm", "start", "--"]), ("foot", ["foot"]),
             ("xfce4-terminal", ["xfce4-terminal", "-x"]), ("tilix", ["tilix", "-e"]),
             ("xterm", ["xterm", "-e"])]


def terminal_argv(script: str) -> list | None:
    """Abre um terminal rodando `sudo <script>` (quando não há como pedir a senha numa janela)."""
    inner = (f"echo 'TaskScope — instalando dependências'; echo; sudo sh -c {shlex.quote(script)}; "
             "echo; read -p 'Pressione Enter para fechar...' _")
    for name, prefix in TERMINALS:
        if shutil.which(name):
            return prefix + ["sh", "-c", inner]
    return None


def distro_family() -> tuple[str, str]:
    """(família para o gerenciador de pacotes, nome bonito da distro)."""
    osr = {}
    for line in read_file("/etc/os-release").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            osr[k] = v.strip().strip('"')
    ids = (osr.get("ID", "") + " " + osr.get("ID_LIKE", "")).lower()
    if any(x in ids for x in ("arch", "manjaro", "endeavour", "cachyos", "garuda")):
        fam = "arch"
    elif any(x in ids for x in ("debian", "ubuntu", "mint", "pop", "elementary", "zorin")):
        fam = "debian"
    elif any(x in ids for x in ("fedora", "rhel", "centos", "nobara")):
        fam = "fedora"
    elif "suse" in ids:
        fam = "suse"
    else:
        fam = "arch"
    return fam, osr.get("PRETTY_NAME") or osr.get("NAME") or "Linux"


def _proc_names() -> set:
    names = set()
    for p in psutil.process_iter(["name"]):
        n = p.info.get("name")
        if n:
            names.add(n)
    return names


def run_diagnostics(sampler=None, version: str = "") -> Report:
    fam, pretty = distro_family()
    r = Report(distro=fam, distro_name=pretty)
    names = _proc_names()

    # ---------------------------------------------------------------- sistema
    try:
        from PySide6 import __version__ as pyside
        from PySide6.QtCore import qVersion
        qt = f"Qt {qVersion()} · PySide6 {pyside}"
    except Exception:
        qt = "—"
    r.system = [
        ("TaskScope", version or "—"),
        ("Distribuição", pretty),
        ("Kernel", platform.release()),
        ("Ambiente gráfico", os.environ.get("XDG_CURRENT_DESKTOP") or "—"),
        ("Sessão", (os.environ.get("XDG_SESSION_TYPE") or "—").capitalize()),
        ("Executando como", "AppImage" if os.environ.get("APPIMAGE") else "código-fonte (Python)"),
        ("Interface", qt),
        ("Python", platform.python_version()),
        ("Processadores lógicos", str(psutil.cpu_count() or "—")),
    ]

    # ---------------------------------------------------------------- dependências
    def dep(cmd, purpose, level, note=""):
        r.deps.append(Dep(cmd, purpose, level, shutil.which(cmd) is not None,
                          _PKG.get(cmd, {}).get(fam, ""), note))

    dep("systemctl", "Aba Serviços (listar, iniciar, parar, habilitar)", ESSENCIAL)
    dep("loginctl", "Aba Usuários (sessões, bloquear, encerrar sessão)", RECOMENDADO)
    dep("pkexec", "Ações de administrador (senha pedida uma vez por sessão)", RECOMENDADO)
    agent = bool(names & set(_POLKIT_AGENTS)) or any("polkit" in n and "agent" in n for n in names)
    r.deps.append(Dep("agente polkit", "Janela que pede a senha de administrador", RECOMENDADO, agent,
                      _PKG["polkit-agent"].get(fam, ""),
                      "" if agent else "nenhum agente de autenticação em execução"))
    dep("ss", "Uso de rede por processo", RECOMENDADO)
    dep("renice", "Mudar prioridade de processos de outros usuários", RECOMENDADO)
    dep("taskset", "Mudar afinidade de processos de outros usuários", RECOMENDADO)
    dep("ionice", "Modo de eficiência (prioridade de disco)", RECOMENDADO)
    dep("chrt", "Prioridade \"Tempo real\"", OPCIONAL)
    dep("xdg-open", "Abrir local do arquivo e pesquisar online", OPCIONAL)
    dep("gcore", "Criar arquivo de despejo", OPCIONAL)

    # ---------------------------------------------------------------- hardware / sensores
    from .collector import cpu_temperature
    t = cpu_temperature()
    mods = {m for m in ("coretemp", "k10temp", "zenpower") if os.path.isdir(f"/sys/module/{m}")}
    if t is not None:
        r.hardware.append(("Temperatura da CPU", True, f"{t:.0f} °C" +
                           (f" (driver {', '.join(sorted(mods))})" if mods else "")))
    else:
        cpu = read_file("/proc/cpuinfo")
        drv = "coretemp" if "GenuineIntel" in cpu else "k10temp" if "AuthenticAMD" in cpu else "do sensor"
        r.hardware.append(("Temperatura da CPU", False,
                           f"não encontrada — o driver {drv} não está carregado "
                           f"(teste: sudo modprobe {drv})" if drv != "do sensor" else
                           "não encontrada — nenhum sensor de CPU exposto pelo kernel"))
    gpus = sampler.gpus if sampler is not None else []
    if not gpus:
        r.hardware.append(("GPU", False, "nenhuma placa de vídeo detectada em /sys/class/drm"))
    for i, g in enumerate(gpus):
        has_util = g.util is not None or g.driver in ("amdgpu", "i915", "xe", "nvidia")
        txt = f"{g.name} · driver {g.driver or '—'}"
        if g.driver == "nvidia":
            ok = shutil.which("nvidia-smi") is not None
            if not ok:
                r.deps.append(Dep("nvidia-smi", "Uso e temperatura da GPU NVIDIA", RECOMENDADO, False,
                                  _PKG["nvidia-smi"].get(fam, "")))
            r.hardware.append((f"GPU {i}", ok, txt + (" · uso via nvidia-smi" if ok else
                                                      " · instale o nvidia-smi para ver o uso")))
        else:
            r.hardware.append((f"GPU {i}", has_util, txt + (" · uso e temperatura disponíveis" if has_util
                                                            else " · o driver não informa o uso")))
    try:
        fdinfo_ok = any("drm-client-id" in read_file(f)
                        for f in glob.glob(f"/proc/{os.getpid()}/fdinfo/*")[:200])
    except OSError:
        fdinfo_ok = False
    if gpus:
        r.hardware.append(("GPU por processo", True,
                           "contadores DRM (fdinfo) do kernel" + ("" if fdinfo_ok else
                           " — aparecem quando algum programa usa a GPU")))
    r.hardware.append(("Rede por processo", shutil.which("ss") is not None,
                       "conexões TCP via ss" if shutil.which("ss") else "precisa do ss (iproute2)"))
    swap = psutil.swap_memory().total
    r.hardware.append(("Swap", swap > 0, f"{swap / 1024 ** 3:.1f} GB".replace(".", ",") if swap else
                       "nenhum swap configurado"))
    return r
