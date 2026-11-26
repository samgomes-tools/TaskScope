"""Índice de arquivos .desktop: identifica quais processos são aplicativos (nome e ícone)."""
from __future__ import annotations

import configparser
import os
import re
import shlex
from dataclasses import dataclass, field

HOME = os.path.expanduser("~")


def data_dirs() -> list[str]:
    dirs = [os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share")]
    dirs += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dirs += ["/usr/share", "/usr/local/share", "/var/lib/flatpak/exports/share",
             os.path.join(HOME, ".local/share/flatpak/exports/share"), "/var/lib/snapd/desktop"]
    out = []
    for d in dirs:
        # Ignora diretórios internos do AppImage (variável herdada do AppRun).
        if d and d not in out and "/tmp/.mount_" not in d and "/_internal" not in d:
            out.append(d)
    return out


@dataclass
class DesktopEntry:
    id: str                    # nome do arquivo sem .desktop
    name: str
    icon: str = ""
    exec: str = ""
    path: str = ""
    comment: str = ""
    wmclass: str = ""
    no_display: bool = False
    keys: set = field(default_factory=set)


def parse_desktop(path: str) -> dict:
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            cp.read_file(f)
    except (OSError, configparser.Error):
        return {}
    if not cp.has_section("Desktop Entry"):
        return {}
    return dict(cp.items("Desktop Entry"))


def localized(d: dict, key: str) -> str:
    lang = (os.environ.get("LANG") or "pt_BR").split(".")[0]
    for k in (f"{key}[{lang}]", f"{key}[{lang.split('_')[0]}]", key):
        if d.get(k):
            return d[k]
    return ""


def exec_binary(exec_line: str) -> str:
    """Primeiro programa real da linha Exec (pula env, flatpak run etc.)."""
    try:
        parts = shlex.split(exec_line.replace("%%", "%"))
    except ValueError:
        parts = exec_line.split()
    parts = [p for p in parts if not re.fullmatch(r"%[a-zA-Z]", p)]
    i = 0
    while i < len(parts):
        p = parts[i]
        if p == "env" or "=" in p and not p.startswith("-") and "/" not in p.split("=")[0]:
            i += 1
            continue
        base = os.path.basename(p)
        if base == "flatpak" and "run" in parts[i:]:
            rest = [x for x in parts[parts.index("run", i) + 1:] if not x.startswith("-")]
            return rest[0] if rest else ""
        if base in ("sh", "bash") and "-c" in parts:
            return ""
        return base
    return ""


class DesktopIndex:
    def __init__(self) -> None:
        self.entries: dict[str, DesktopEntry] = {}
        self.by_key: dict[str, DesktopEntry] = {}
        self.reload()

    def reload(self) -> None:
        self.entries.clear()
        self.by_key.clear()
        for d in data_dirs():
            appdir = os.path.join(d, "applications")
            if not os.path.isdir(appdir):
                continue
            for root, _dirs, files in os.walk(appdir):
                for fn in files:
                    if not fn.endswith(".desktop"):
                        continue
                    rel = os.path.relpath(os.path.join(root, fn), appdir)
                    did = rel[:-8].replace("/", "-")
                    if did in self.entries:      # o primeiro diretório tem prioridade
                        continue
                    raw = parse_desktop(os.path.join(root, fn))
                    if not raw or raw.get("Type", "Application") != "Application":
                        continue
                    e = DesktopEntry(
                        id=did, name=localized(raw, "Name") or did, icon=raw.get("Icon", ""),
                        exec=raw.get("Exec", ""), path=os.path.join(root, fn),
                        comment=localized(raw, "Comment"),
                        wmclass=raw.get("StartupWMClass", ""),
                        no_display=raw.get("NoDisplay", "").lower() == "true"
                        or raw.get("Hidden", "").lower() == "true")
                    self.entries[did] = e
        # Chaves de busca: app visível tem prioridade sobre NoDisplay.
        for e in sorted(self.entries.values(), key=lambda x: not x.no_display):
            keys = {e.id.lower(), e.id.lower().split(".")[-1]}
            b = exec_binary(e.exec).lower()
            if b:
                keys.add(b)
            if e.wmclass:
                keys.add(e.wmclass.lower())
            e.keys = keys
            if e.no_display:
                continue
            for k in keys:
                if k and k not in self.by_key:
                    self.by_key[k] = e

    def match_process(self, name: str, exe: str, cmdline: list[str], cgroup: str) -> DesktopEntry | None:
        # 1) Escopo systemd do lançador (app-<lançador>-<id>-<aleatório>.scope / @.service)
        e = self.match_cgroup(cgroup)
        if e:
            return e
        # 2) Nome do executável
        cands = []
        if exe:
            cands.append(os.path.basename(exe).lower())
        if cmdline:
            cands.append(os.path.basename(cmdline[0]).lower())
            # Interpretadores: python3 /usr/bin/app → app
            if cands[-1].startswith(("python", "java", "node", "electron")) and len(cmdline) > 1:
                for arg in cmdline[1:3]:
                    if not arg.startswith("-"):
                        cands.append(os.path.basename(arg).lower().removesuffix(".py"))
                        break
        cands.append(name.lower())
        for c in cands:
            if c in self.by_key:
                return self.by_key[c]
        return None

    _scope_re = re.compile(r"app-(.+?)(?:@[0-9a-f]*)?(?:-[0-9]+)?\.(?:scope|service)$")

    def match_cgroup(self, cgroup: str) -> DesktopEntry | None:
        if not cgroup or "/app.slice/" not in cgroup and "app-" not in cgroup:
            return None
        leaf = cgroup.rstrip("/").rsplit("/", 1)[-1]
        m = self._scope_re.match(leaf)
        if not m:
            return None
        ident = m.group(1).replace("\\x2d", "-")
        tries = [ident]
        if "-" in ident:
            tries.append(ident.split("-", 1)[1])          # remove o lançador (gnome-, kde-, flatpak-)
        for t in tries:
            e = self.entries.get(t)
            if e and not e.no_display:
                return e
        return None


def icon_theme_name() -> str:
    kde = os.path.join(HOME, ".config/kdeglobals")
    if os.path.exists(kde):
        cp = configparser.RawConfigParser(strict=False, interpolation=None)
        try:
            cp.read(kde, encoding="utf-8")
            if cp.has_option("Icons", "Theme"):
                return cp.get("Icons", "Theme")
        except configparser.Error:
            pass
        return "breeze-dark"
    gtk = os.path.join(HOME, ".config/gtk-3.0/settings.ini")
    if os.path.exists(gtk):
        cp = configparser.RawConfigParser(strict=False, interpolation=None)
        try:
            cp.read(gtk, encoding="utf-8")
            if cp.has_option("Settings", "gtk-icon-theme-name"):
                return cp.get("Settings", "gtk-icon-theme-name")
        except configparser.Error:
            pass
    for t in ("breeze-dark", "breeze", "Papirus-Dark", "Adwaita", "hicolor"):
        if os.path.isdir(f"/usr/share/icons/{t}"):
            return t
    return "hicolor"


def icon_search_paths() -> list[str]:
    return [os.path.join(d, "icons") for d in data_dirs()] + [os.path.join(HOME, ".icons")]


def find_icon_file(icon: str) -> str:
    """Busca manual de um ícone (quando o tema do Qt não encontra)."""
    if not icon:
        return ""
    if os.path.isabs(icon):
        return icon if os.path.exists(icon) else ""
    for d in data_dirs():
        for sub in ("icons/hicolor/scalable/apps", "icons/hicolor/48x48/apps",
                    "icons/hicolor/64x64/apps", "icons/hicolor/128x128/apps",
                    "icons/hicolor/256x256/apps", "icons/hicolor/32x32/apps", "pixmaps"):
            for ext in (".svg", ".png", ".xpm"):
                p = os.path.join(d, sub, icon + ext)
                if os.path.exists(p):
                    return p
    return ""
