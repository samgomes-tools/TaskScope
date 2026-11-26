"""Utilidades comuns: ambiente limpo para programas do sistema, formatação e shell root."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import threading

_BUNDLE_VARS = ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH",
                "QT_QPA_PLATFORM_PLUGIN_PATH", "APPDIR", "APPIMAGE", "ARGV0", "OWD")


def sys_env(extra: dict | None = None) -> dict:
    """Ambiente sem as bibliotecas do AppImage/PyInstaller, para rodar binários do sistema."""
    env = dict(os.environ)
    for var in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
        orig = env.pop(var + "_ORIG", None)
        if orig is not None:
            env[var] = orig
        else:
            env.pop(var, None)
    for var in _BUNDLE_VARS:
        env.pop(var, None)
    env.setdefault("LANG", "C.UTF-8")
    if extra:
        env.update(extra)
    return env


def run(cmd: list[str], timeout: float = 10, env_extra: dict | None = None) -> tuple[int, str]:
    """Executa um programa do sistema e devolve (código, saída)."""
    if not shutil.which(cmd[0]):
        return 127, f"{cmd[0]} não encontrado"
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=sys_env(env_extra), errors="replace")
        return p.returncode, (p.stdout + (p.stderr if p.returncode else ""))
    except subprocess.TimeoutExpired:
        return 124, "tempo esgotado"
    except OSError as e:
        return 126, str(e)


def spawn(cmd: list[str], env_extra: dict | None = None) -> None:
    """Inicia um programa desacoplado do TaskScope."""
    subprocess.Popen(cmd, env=sys_env(env_extra), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def open_path(path: str) -> None:
    spawn(["xdg-open", path])


# ---------------------------------------------------------------- formatação
def fmt_bytes(n: float | None, digits: int = 1) -> str:
    if n is None:
        return "—"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            if unit == "B":
                return f"{n:.0f} B"
            return f"{n:.{digits}f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB"


def fmt_rate(n: float | None) -> str:
    if n is None:
        return "—"
    if n < 1:
        return "0 MB/s"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB/s"
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB/s".replace(".", ",")
    return f"{n / 1024 / 1024:.1f} MB/s".replace(".", ",")


def fmt_bits(n_bytes_per_s: float | None) -> str:
    """Taxa de rede em bits, como no Gerenciador de Tarefas do Windows."""
    if n_bytes_per_s is None:
        return "—"
    b = n_bytes_per_s * 8
    for unit in ("bps", "Kbps", "Mbps", "Gbps"):
        if b < 1000 or unit == "Gbps":
            return (f"{b:.0f} {unit}" if unit == "bps" else f"{b:.1f} {unit}").replace(".", ",")
        b /= 1000
    return f"{b:.1f} Gbps"


def fmt_pct(v: float | None, digits: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:.{digits}f}%".replace(".", ",")


def fmt_duration(sec: float | None) -> str:
    if sec is None:
        return "—"
    sec = int(sec)
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return f"{d}:{h:02d}:{m:02d}:{s:02d}"
    return f"{h}:{m:02d}:{s:02d}"


def fmt_freq(mhz: float | None) -> str:
    if not mhz:
        return "—"
    return f"{mhz / 1000:.2f} GHz".replace(".", ",")


def read_file(path: str, default: str = "") -> str:
    try:
        with open(path, "r", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


# ---------------------------------------------------------------- shell root
class RootShell:
    """Um único `pkexec /bin/sh` por sessão: a senha é pedida só uma vez."""

    _lock = threading.Lock()
    _proc: subprocess.Popen | None = None

    @classmethod
    def available(cls) -> bool:
        return shutil.which("pkexec") is not None

    @classmethod
    def _ensure(cls) -> bool:
        if cls._proc and cls._proc.poll() is None:
            return True
        if not cls.available():
            return False
        try:
            cls._proc = subprocess.Popen(
                ["pkexec", "/bin/sh"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, env=sys_env(), bufsize=1)
        except OSError:
            cls._proc = None
            return False
        # Confirma que a autenticação passou.
        rc, out = cls._send("id -u")
        if rc != 0 or out.strip() != "0":
            cls.close()
            return False
        return True

    @classmethod
    def _send(cls, command: str) -> tuple[int, str]:
        p = cls._proc
        assert p and p.stdin and p.stdout
        marker = "__TASKSCOPE_RC__"
        try:
            p.stdin.write(f"( {command} ) 2>&1; echo {marker}$?\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError):
            return 126, "Autenticação cancelada ou negada."
        lines = []
        for line in p.stdout:
            if line.startswith(marker):
                try:
                    return int(line[len(marker):].strip()), "".join(lines)
                except ValueError:
                    return 1, "".join(lines)
            lines.append(line)
        return 126, "Autenticação cancelada ou negada."

    @classmethod
    def run(cls, argv: list[str]) -> tuple[int, str]:
        with cls._lock:
            if not cls._ensure():
                return 126, "Não foi possível obter privilégios de administrador (pkexec)."
            return cls._send(" ".join(shlex.quote(a) for a in argv))

    @classmethod
    def active(cls) -> bool:
        return bool(cls._proc and cls._proc.poll() is None)

    @classmethod
    def close(cls) -> None:
        p = cls._proc
        cls._proc = None
        if p and p.poll() is None:
            try:
                p.stdin.write("exit\n")
                p.stdin.flush()
                p.wait(1)
            except Exception:
                p.kill()
