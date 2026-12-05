"""Ícones vetoriais simples (traço), desenhados na cor pedida."""
from __future__ import annotations

import os

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..core import desktop as dsk
from . import theme as T

_P = {
    "processes": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
                 '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "performance": '<polyline points="2,13 6,13 9,5 13,19 16,10 18,13 22,13"/>',
    "history": '<circle cx="12" cy="12" r="9"/><polyline points="12,7 12,12 15.5,14"/>',
    "startup": '<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.8 3.3-5.5 6.5-5.5s5.7 1.7 6.5 5.5"/>'
             '<circle cx="17" cy="9" r="2.6"/><path d="M16.5 14.6c2.6.2 4.3 1.8 5 4.6"/>',
    "details": '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/>'
               '<line x1="8" y1="18" x2="21" y2="18"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/>'
               '<circle cx="4" cy="18" r="1"/>',
    "services": '<path d="M10 3h4v3.2l2.3 1 2.3-2.3 2.8 2.8-2.3 2.3 1 2.3H21v4h-3.2l-1 2.3 2.3 2.3-2.8 2.8'
                '-2.3-2.3-2.3 1V21h-4v-3.2l-2.3-1-2.3 2.3-2.8-2.8 2.3-2.3-1-2.3H3v-4h3.2l1-2.3L4.9 7.7l2.8-2.8'
                ' 2.3 2.3 1-1z"/><circle cx="12" cy="12" r="3"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8'
                'l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 1 1-4 0v-.1A1.6 1.6 0 0 0 9 19.4a1.6 1.6 0 0 0-1.8.3'
                'l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0-1.1-2.7H3a2 2 0 1 1 0-4h.1A1.6 1.6 0 0 0 4.6 9'
                'a1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5'
                'V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1'
                'a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/>',
    "run": '<rect x="3" y="4" width="18" height="16" rx="2"/><polygon points="10,9 15,12 10,15"/>',
    "end": '<circle cx="12" cy="12" r="9"/><line x1="9" y1="9" x2="15" y2="15"/><line x1="15" y1="9" x2="9" y2="15"/>',
    "leaf": '<path d="M5 19c0-9 5-14 15-14 0 10-5 15-14 15"/><path d="M5 19 13 11"/>',
    "search": '<circle cx="11" cy="11" r="7"/><line x1="16.5" y1="16.5" x2="21" y2="21"/>',
    "menu": '<line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="18" x2="20" y2="18"/>',
    "pause": '<rect x="6" y="5" width="4" height="14"/><rect x="14" y="5" width="4" height="14"/>',
    "app": '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="3" y1="8" x2="21" y2="8"/>',
    "cog": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "folder": '<path d="M3 6h6l2 2h10v11H3z"/>',
    "info": '<circle cx="12" cy="12" r="9"/><line x1="12" y1="11" x2="12" y2="17"/><circle cx="12" cy="7.5" r=".6"/>',
    "tree": '<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/>'
            '<rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>',
    "bolt": '<polygon points="13,2 4,14 11,14 10,22 20,9 13,9"/>',
    "play": '<polygon points="7,4 19,12 7,20"/>',
    "prio": '<path d="M7 20V5M3 9l4-4 4 4"/><path d="M17 4v15M13 15l4 4 4-4"/>',
    "chip": '<rect x="6" y="6" width="12" height="12" rx="1"/><rect x="9.5" y="9.5" width="5" height="5"/>'
            '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "save": '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="15" y1="4" x2="15" y2="20"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16,17 21,12 16,7"/>'
              '<line x1="21" y1="12" x2="9" y2="12"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "check": '<polyline points="5,12.5 10,17.5 19,7"/>',
    "shield": '<path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><polyline points="20,4 20,11 13,11"/>',
}


def svg(name: str, color: str | None = None, width: float = 1.8) -> str:
    color = color or T.TEXT
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{_P[name]}</svg>')


_cache: dict = {}


def clear_cache() -> None:
    """Esquece os ícones desenhados (as cores mudam com o tema)."""
    _cache.clear()
    _theme_cache.clear()
    for k in [k for k, v in _app_icons.items() if v is _fallback.get("app")]:
        _app_icons.pop(k, None)
    _fallback.clear()


_fallback: dict = {}


def icon(name: str, color: str | None = None, size: int = 20) -> QIcon:
    color = color or T.TEXT
    key = (name, color, size)
    if key in _cache:
        return _cache[key]
    r = QSvgRenderer(QByteArray(svg(name, color).encode()))
    ic = QIcon()
    for s in (size, size * 2):
        pm = QPixmap(QSize(s, s))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        r.render(p)
        p.end()
        ic.addPixmap(pm)
    _cache[key] = ic
    return ic


APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#31363b"/><stop offset="1" stop-color="#232629"/></linearGradient>
<linearGradient id="a" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#3daee9"/>
<stop offset="1" stop-color="#1d99f3"/></linearGradient></defs>
<rect x="8" y="8" width="240" height="240" rx="44" fill="url(#g)" stroke="#4d4d4d" stroke-width="6"/>
<g stroke="#3e4349" stroke-width="3">
<line x1="40" y1="88" x2="216" y2="88"/><line x1="40" y1="128" x2="216" y2="128"/>
<line x1="40" y1="168" x2="216" y2="168"/></g>
<path d="M40 200 L40 150 L76 150 L98 84 L130 186 L154 118 L172 150 L216 150 L216 200 Z" fill="#3daee9" opacity=".2"/>
<polyline points="40,150 76,150 98,84 130,186 154,118 172,150 216,150" fill="none"
 stroke="url(#a)" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="40" y="206" width="176" height="14" rx="7" fill="#27ae60"/>
</svg>"""


def app_icon() -> QIcon:
    r = QSvgRenderer(QByteArray(APP_ICON_SVG.encode()))
    ic = QIcon()
    for s in (16, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        r.render(p)
        p.end()
        ic.addPixmap(pm)
    return ic


_app_icons: dict[str, QIcon] = {}


def _app_fallback() -> QIcon:
    if "app" not in _fallback:
        _fallback["app"] = icon("app", T.TEXT_DIM)
    return _fallback["app"]


def app_icon_for(name: str) -> QIcon:
    """Ícone de um app pelo campo Icon= do .desktop (tema do sistema ou arquivo)."""
    if not name:
        return _app_fallback()
    if name in _app_icons:
        return _app_icons[name]
    if name == "__taskscope__":
        _app_icons[name] = app_icon()
        return _app_icons[name]
    ic = QIcon()
    if os.path.isabs(name):
        ic = QIcon(name) if os.path.exists(name) else QIcon()
    else:
        ic = QIcon.fromTheme(name)
        if ic.isNull():
            f = dsk.find_icon_file(name)
            if f:
                ic = QIcon(f)
    if ic.isNull():
        ic = _app_fallback()
    _app_icons[name] = ic
    return ic


def setup_icon_theme() -> None:
    paths = [p for p in dsk.icon_search_paths() if os.path.isdir(p)]
    QIcon.setThemeSearchPaths(paths + QIcon.themeSearchPaths())
    sync_icon_theme()
    QIcon.setFallbackThemeName("hicolor")


def sync_icon_theme() -> None:
    """Breeze ou Breeze Escuro conforme o tema (a menos que o KDE tenha outro tema de ícones escolhido)."""
    name = dsk.icon_theme_name()
    if name in ("breeze", "breeze-dark"):
        name = "breeze-dark" if T.IS_DARK else "breeze"
    if QIcon.themeName() != name:
        QIcon.setThemeName(name)


_theme_cache: dict = {}


def clear_cache() -> None:
    """Esquece os ícones desenhados (as cores mudam com o tema)."""
    _cache.clear()
    _theme_cache.clear()
    for k in [k for k, v in _app_icons.items() if v is _fallback.get("app")]:
        _app_icons.pop(k, None)
    _fallback.clear()


_fallback: dict = {}


def process_icon(name: str, kernel: bool = False, size: int = 16) -> QIcon:
    """Ícone do tema do sistema com o nome do processo, se existir; senão a engrenagem discreta."""
    if kernel:
        return icon("cog", T.TEXT_FAINT, size)
    key = (name, size)
    ic = _theme_cache.get(key)
    if ic is None:
        ic = QIcon.fromTheme(name) if name and QIcon.hasThemeIcon(name) else None
        if ic is None or ic.isNull():
            ic = icon("cog", T.TEXT_DIM, size)
        _theme_cache[key] = ic
    return ic
