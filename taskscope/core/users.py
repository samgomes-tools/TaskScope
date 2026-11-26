"""Sessões de usuários (loginctl) e ações de desconectar/encerrar."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import psutil

from .util import RootShell, run


@dataclass
class Session:
    id: str
    user: str
    uid: int
    seat: str
    tty: str
    kind: str           # x11 / wayland / tty
    state: str          # active / online / closing
    remote: bool
    since: float


def list_sessions() -> list[Session]:
    rc, out = run(["loginctl", "list-sessions", "--no-pager", "--output=json"], timeout=5)
    sessions = []
    if rc == 0:
        try:
            data = json.loads(out or "[]")
        except json.JSONDecodeError:
            data = []
        for s in data:
            sid = str(s.get("session", ""))
            info = {}
            rc2, show = run(["loginctl", "show-session", sid, "--no-pager",
                             "-p", "Type", "-p", "State", "-p", "Remote", "-p", "Timestamp",
                             "-p", "TTY", "-p", "Class"], timeout=5)
            if rc2 == 0:
                for line in show.splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        info[k] = v
            if info.get("Class") == "manager" or info.get("Class") == "manager-early":
                continue
            sessions.append(Session(
                id=sid, user=s.get("user", "?"), uid=int(s.get("uid", -1)),
                seat=s.get("seat") or "", tty=s.get("tty") or info.get("TTY", ""),
                kind=info.get("Type", ""), state=s.get("state") or info.get("State", ""),
                remote=info.get("Remote") == "yes", since=0))
        return sessions
    # Sem systemd-logind: usa utmp.
    for u in psutil.users():
        sessions.append(Session(id=u.terminal or "?", user=u.name, uid=-1, seat="",
                                tty=u.terminal or "", kind="tty", state="active",
                                remote=bool(u.host), since=u.started))
    return sessions


def terminate_session(sid: str) -> tuple[int, str]:
    rc, out = run(["loginctl", "terminate-session", sid], timeout=10)
    if rc == 0:
        return rc, out
    return RootShell.run(["loginctl", "terminate-session", sid])


def lock_session(sid: str) -> tuple[int, str]:
    return run(["loginctl", "lock-session", sid], timeout=10)


def terminate_user(user: str) -> tuple[int, str]:
    rc, out = run(["loginctl", "terminate-user", user], timeout=10)
    if rc == 0:
        return rc, out
    return RootShell.run(["loginctl", "terminate-user", user])


def me() -> str:
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return str(os.getuid())


def fmt_since(ts: float) -> str:
    return time.strftime("%d/%m %H:%M", time.localtime(ts)) if ts else "—"
