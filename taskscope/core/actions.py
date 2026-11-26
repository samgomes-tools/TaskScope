"""Ações sobre processos. Tenta como usuário; se faltar permissão, usa o shell root (pkexec)."""
from __future__ import annotations

import os
import shutil
import signal

import psutil

from .util import RootShell, spawn, sys_env

# Classes de prioridade no estilo do Windows → valor nice do Linux
PRIORITIES = [
    ("Tempo real", None),
    ("Alta", -10),
    ("Acima do normal", -5),
    ("Normal", 0),
    ("Abaixo do normal", 5),
    ("Baixa", 19),
]


def priority_label(nice: int) -> str:
    if nice <= -15:
        return "Alta"
    if nice < -2:
        return "Alta" if nice <= -10 else "Acima do normal"
    if nice <= 2:
        return "Normal"
    if nice < 15:
        return "Abaixo do normal"
    return "Baixa"


class ActionError(Exception):
    pass


def _root(argv: list[str]) -> None:
    rc, out = RootShell.run(argv)
    if rc != 0:
        raise ActionError(out.strip() or f"Falhou (código {rc}).")


def tree(pid: int) -> list[int]:
    try:
        p = psutil.Process(pid)
        kids = p.children(recursive=True)
    except psutil.Error:
        return [pid]
    return [c.pid for c in kids] + [pid]


def send_signal(pids: list[int], sig: int) -> list[str]:
    """Envia o sinal; devolve mensagens de erro (vazio = ok)."""
    errors, need_root = [], []
    for pid in pids:
        if pid in (1, os.getpid()):
            errors.append(f"PID {pid} não pode ser finalizado por aqui.")
            continue
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
        except PermissionError:
            need_root.append(pid)
    if need_root:
        try:
            _root(["kill", f"-{int(sig)}"] + [str(p) for p in need_root])
        except ActionError as e:
            errors.append(str(e))
    return errors


def end_task(pids: list[int], force: bool = False) -> list[str]:
    return send_signal(pids, signal.SIGKILL if force else signal.SIGTERM)


def end_tree(pid: int, force: bool = False) -> list[str]:
    return end_task(tree(pid), force)


def suspend(pids: list[int]) -> list[str]:
    return send_signal(pids, signal.SIGSTOP)


def resume(pids: list[int]) -> list[str]:
    return send_signal(pids, signal.SIGCONT)


def set_nice(pids: list[int], value: int) -> list[str]:
    errors, need_root = [], []
    for pid in pids:
        try:
            psutil.Process(pid).nice(value)
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            need_root.append(pid)
    if need_root:
        try:
            _root(["renice", "-n", str(int(value)), "-p"] + [str(p) for p in need_root])
        except ActionError as e:
            errors.append(str(e))
    return errors


def set_realtime(pids: list[int]) -> list[str]:
    errors = []
    for pid in pids:
        try:
            _root(["chrt", "-r", "-p", "10", str(int(pid))])
        except ActionError as e:
            errors.append(str(e))
    return errors


def set_affinity(pids: list[int], cpus: list[int]) -> list[str]:
    errors, need_root = [], []
    for pid in pids:
        try:
            psutil.Process(pid).cpu_affinity(cpus)
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            need_root.append(pid)
    for pid in need_root:
        try:
            _root(["taskset", "-a", "-p", "-c", ",".join(str(c) for c in cpus), str(int(pid))])
        except ActionError as e:
            errors.append(str(e))
    return errors


def efficiency(pids: list[int], on: bool) -> list[str]:
    """Modo de eficiência: prioridade mínima de CPU e de disco (como no Windows 11)."""
    errors = set_nice(pids, 19 if on else 0)
    for pid in pids:
        try:
            p = psutil.Process(pid)
            if on:
                p.ionice(psutil.IOPRIO_CLASS_IDLE)
            else:
                p.ionice(psutil.IOPRIO_CLASS_BE, 4)
        except psutil.AccessDenied:
            try:
                _root(["ionice", "-c", "3" if on else "2", "-p", str(int(pid))]
                      if on else ["ionice", "-c", "2", "-n", "4", "-p", str(int(pid))])
            except ActionError as e:
                errors.append(str(e))
        except (psutil.Error, OSError, AttributeError):
            pass
    return errors


def is_efficiency(pid: int) -> bool:
    try:
        p = psutil.Process(pid)
        return p.nice() >= 19 and p.ionice().ioclass == psutil.IOPRIO_CLASS_IDLE
    except (psutil.Error, OSError, AttributeError):
        return False


def gcore_available() -> bool:
    return shutil.which("gcore") is not None


def create_dump(pid: int, out_dir: str) -> str:
    """Arquivo de despejo (core dump) com o gcore do gdb."""
    prefix = os.path.join(out_dir, f"core-{pid}")
    _root(["gcore", "-o", prefix, str(int(pid))])
    path = f"{prefix}.{pid}"
    try:
        _root(["chown", f"{os.getuid()}:{os.getgid()}", path])
    except ActionError:
        pass
    return path


def run_new_task(command: str, admin: bool = False) -> None:
    import shlex
    argv = shlex.split(command)
    if not argv:
        raise ActionError("Digite um programa para executar.")
    exe = shutil.which(os.path.expanduser(argv[0]))
    if not exe and not os.path.exists(os.path.expanduser(argv[0])):
        raise ActionError(f"O programa \"{argv[0]}\" não foi encontrado.")
    argv[0] = exe or os.path.expanduser(argv[0])
    if admin:
        env = sys_env()
        keep = [f"{k}={env[k]}" for k in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY",
                                           "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
                if env.get(k)]
        spawn(["pkexec", "env"] + keep + argv)
    else:
        spawn(argv)


def systemd_unit_of(pid: int) -> tuple[str, bool]:
    """(unidade, é de usuário?) a partir do cgroup."""
    try:
        with open(f"/proc/{pid}/cgroup") as f:
            cg = f.read()
    except OSError:
        return "", False
    path = ""
    for line in cg.splitlines():
        if line.startswith("0::"):
            path = line[3:]
    parts = [p for p in path.split("/") if p]
    user = "user@" in path
    for part in reversed(parts):
        if part.endswith(".service"):
            return part, user
    return "", user
