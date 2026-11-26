"""Aplicativos de inicialização (XDG autostart)."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass

from .desktop import HOME, exec_binary, localized, parse_desktop

USER_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "autostart")
SYSTEM_DIRS = [os.path.join(d, "autostart") for d in
               (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if d]


@dataclass
class StartupItem:
    file: str            # nome do arquivo .desktop
    name: str
    comment: str
    exec: str
    icon: str
    enabled: bool
    scope: str           # "Usuário" ou "Sistema"
    path: str            # arquivo em vigor
    system_path: str     # cópia do sistema (se existir)
    applies: bool        # vale para o ambiente atual (OnlyShowIn/NotShowIn)

    @property
    def binary(self) -> str:
        return exec_binary(self.exec)


def _is_enabled(d: dict) -> bool:
    if d.get("Hidden", "").lower() == "true":
        return False
    if d.get("X-GNOME-Autostart-enabled", "true").lower() == "false":
        return False
    if d.get("X-KDE-autostart-enabled", "true").lower() == "false":
        return False
    return True


def _applies(d: dict) -> bool:
    desk = {x.lower() for x in (os.environ.get("XDG_CURRENT_DESKTOP") or "").split(":") if x}
    only = {x.lower() for x in d.get("OnlyShowIn", "").split(";") if x}
    nots = {x.lower() for x in d.get("NotShowIn", "").split(";") if x}
    if only and not (only & desk):
        return False
    if nots & desk:
        return False
    return True


def list_items() -> list[StartupItem]:
    files: dict[str, tuple[str, str]] = {}     # nome -> (caminho efetivo, caminho do sistema)
    for d in reversed(SYSTEM_DIRS):
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.endswith(".desktop"):
                    files[fn] = (os.path.join(d, fn), os.path.join(d, fn))
    if os.path.isdir(USER_DIR):
        for fn in os.listdir(USER_DIR):
            if fn.endswith(".desktop"):
                sys_path = files.get(fn, ("", ""))[1]
                files[fn] = (os.path.join(USER_DIR, fn), sys_path)
    out = []
    for fn, (path, sys_path) in files.items():
        d = parse_desktop(path)
        if not d:
            continue
        base = parse_desktop(sys_path) if sys_path and sys_path != path else {}
        merged = {**base, **d}
        out.append(StartupItem(
            file=fn, name=localized(merged, "Name") or fn[:-8], comment=localized(merged, "Comment"),
            exec=merged.get("Exec", ""), icon=merged.get("Icon", ""), enabled=_is_enabled(d),
            scope="Usuário" if path.startswith(USER_DIR) and not sys_path else "Sistema",
            path=path, system_path=sys_path, applies=_applies(merged)))
    out.sort(key=lambda i: i.name.lower())
    return out


def _write_kv(path: str, updates: dict) -> None:
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    out, in_entry, done = [], False, set()
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            if in_entry:
                for k, v in updates.items():
                    if k not in done:
                        out.append(f"{k}={v}")
                        done.add(k)
            in_entry = s == "[Desktop Entry]"
        elif in_entry and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in updates:
                out.append(f"{k}={updates[k]}")
                done.add(k)
                continue
        out.append(line)
    if in_entry:
        for k, v in updates.items():
            if k not in done:
                out.append(f"{k}={v}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def set_enabled(item: StartupItem, enabled: bool) -> None:
    """Habilita/desabilita sem precisar de root: usa uma cópia em ~/.config/autostart."""
    os.makedirs(USER_DIR, exist_ok=True)
    user_path = os.path.join(USER_DIR, item.file)
    if not os.path.exists(user_path):
        shutil.copy2(item.path, user_path)
    value = "false" if enabled else "true"
    upd = {"Hidden": value}
    d = parse_desktop(user_path)
    if "X-GNOME-Autostart-enabled" in d or not enabled:
        upd["X-GNOME-Autostart-enabled"] = "true" if enabled else "false"
    if "X-KDE-autostart-enabled" in d:
        upd["X-KDE-autostart-enabled"] = "true" if enabled else "false"
    _write_kv(user_path, upd)


def add_item(name: str, command: str, comment: str = "") -> str:
    os.makedirs(USER_DIR, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_." else "-" for c in name).strip("-") or "app"
    path = os.path.join(USER_DIR, f"{safe}.desktop")
    i = 2
    while os.path.exists(path):
        path = os.path.join(USER_DIR, f"{safe}-{i}.desktop")
        i += 1
    with open(path, "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\n"
                f"Name={name}\nExec={command}\nComment={comment}\n"
                "X-GNOME-Autostart-enabled=true\n")
    return path


def remove_item(item: StartupItem) -> bool:
    """Remove só itens do usuário; itens do sistema são desabilitados."""
    user_path = os.path.join(USER_DIR, item.file)
    if item.system_path:
        set_enabled(item, False)
        return False
    if os.path.exists(user_path):
        os.remove(user_path)
    return True
