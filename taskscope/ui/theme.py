"""Tema no padrão do KDE (Breeze).

Três modos:
  * "system" — segue o esquema de cores do Plasma (lido de ~/.config/kdeglobals); fora do KDE,
               usa Breeze Escuro ou Breeze Claro conforme a preferência clara/escura do sistema.
  * "dark"   — Breeze Escuro (cores oficiais do BreezeDark.colors do Plasma 6).
  * "light"  — Breeze Claro (cores oficiais do BreezeLight.colors do Plasma 6).

As cores ficam em variáveis do módulo (BG, TEXT, ACCENT...). Use sempre `T.NOME` no momento do
desenho, nunca copie o valor no import: `apply()` troca a paleta inteira.
"""
from __future__ import annotations

import configparser
import os
import tempfile

THEMES = [("system", "Sistema (esquema de cores do KDE)"), ("dark", "Breeze Escuro"), ("light", "Breeze Claro")]

# ------------------------------------------------------------------ paletas Breeze
# Chaves no formato do kdeglobals: (grupo, chave) → "r,g,b"
BREEZE_DARK = {
    "window": "32,35,38", "window_alt": "41,44,48",
    "view": "20,22,24", "view_alt": "29,31,34",
    "button": "41,44,48", "header": "41,44,48", "tooltip": "41,44,48",
    "text": "252,252,252", "text_inactive": "161,169,177",
    "selection": "61,174,233", "selection_text": "252,252,252",
    "focus": "61,174,233", "hover": "61,174,233",
    "link": "29,153,243", "negative": "218,68,83", "neutral": "246,116,0", "positive": "39,174,96",
}
BREEZE_LIGHT = {
    "window": "239,240,241", "window_alt": "227,229,231",
    "view": "255,255,255", "view_alt": "247,247,247",
    "button": "252,252,252", "header": "222,224,226", "tooltip": "247,247,247",
    "text": "35,38,41", "text_inactive": "112,125,138",
    "selection": "61,174,233", "selection_text": "255,255,255",
    "focus": "61,174,233", "hover": "61,174,233",
    "link": "41,128,185", "negative": "218,68,83", "neutral": "246,116,0", "positive": "39,174,96",
}

# Onde cada cor mora no kdeglobals
_KDE_KEYS = {
    "window": ("Colors:Window", "BackgroundNormal"), "window_alt": ("Colors:Window", "BackgroundAlternate"),
    "view": ("Colors:View", "BackgroundNormal"), "view_alt": ("Colors:View", "BackgroundAlternate"),
    "button": ("Colors:Button", "BackgroundNormal"), "header": ("Colors:Header", "BackgroundNormal"),
    "tooltip": ("Colors:Tooltip", "BackgroundNormal"),
    "text": ("Colors:Window", "ForegroundNormal"), "text_inactive": ("Colors:Window", "ForegroundInactive"),
    "selection": ("Colors:Selection", "BackgroundNormal"),
    "selection_text": ("Colors:Selection", "ForegroundNormal"),
    "focus": ("Colors:View", "DecorationFocus"), "hover": ("Colors:View", "DecorationHover"),
    "link": ("Colors:View", "ForegroundLink"), "negative": ("Colors:View", "ForegroundNegative"),
    "neutral": ("Colors:View", "ForegroundNeutral"), "positive": ("Colors:View", "ForegroundPositive"),
}


def _hex(rgb: str) -> str:
    parts = [int(float(x)) for x in rgb.replace(" ", "").split(",")[:3]]
    return "#{:02x}{:02x}{:02x}".format(*[max(0, min(255, v)) for v in parts])


def _rgb(hexc: str) -> tuple[int, int, int]:
    h = hexc.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """Mistura a cor a com b (t=0 → a, t=1 → b)."""
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#{:02x}{:02x}{:02x}".format(round(ra + (rb - ra) * t), round(ga + (gb - ga) * t),
                                        round(ba + (bb - ba) * t))


def rgba(hexc: str, alpha: float) -> str:
    r, g, b = _rgb(hexc)
    return f"rgba({r}, {g}, {b}, {int(alpha * 255)})"


def luminance(hexc: str) -> float:
    r, g, b = _rgb(hexc)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def kdeglobals_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "kdeglobals")


def read_kdeglobals(path: str | None = None) -> tuple[dict | None, str | None]:
    """Lê o esquema de cores e a fonte do Plasma. Devolve (cores, família da fonte) ou (None, None)."""
    path = path or kdeglobals_path()
    if not os.path.isfile(path):
        return None, None
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            cp.read_file(fh)
    except (OSError, configparser.Error):
        return None, None
    font = None
    if cp.has_option("General", "font"):
        font = cp.get("General", "font").split(",")[0].strip() or None
    if not cp.has_section("Colors:Window") or not cp.has_section("Colors:View"):
        return None, font
    base = dict(BREEZE_DARK)
    try:
        win = _hex(cp.get("Colors:Window", "BackgroundNormal"))
        base = dict(BREEZE_DARK if luminance(win) < 0.5 else BREEZE_LIGHT)
    except (configparser.Error, ValueError, IndexError):
        pass
    for key, (sec, opt) in _KDE_KEYS.items():
        if cp.has_option(sec, opt):
            base[key] = cp.get(sec, opt)
    # Cor de destaque escolhida em Configurações do sistema → Cores (Plasma 5.25+)
    if cp.has_option("General", "AccentColor"):
        acc = cp.get("General", "AccentColor")
        for k in ("selection", "focus", "hover"):
            base[k] = acc
    try:
        return {k: _hex(v) for k, v in base.items()}, font
    except (ValueError, IndexError):
        return None, font


def system_prefers_dark() -> bool:
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorScheme"):
            cs = hints.colorScheme()
            if cs == Qt.ColorScheme.Light:
                return False
            if cs == Qt.ColorScheme.Dark:
                return True
    except Exception:
        pass
    return True


# ------------------------------------------------------------------ variáveis do tema atual
MODE = "system"
IS_DARK = True
SOURCE = "Breeze Escuro"

BG = BG_HEAD = BG_DARK = BG_PANEL = BG_ALT = BG_INPUT = BG_BUTTON = BG_TOOLTIP = ""
BORDER = BORDER_INPUT = BORDER_SOFT = ""
TEXT = TEXT_DIM = TEXT_FAINT = TITLE = ""
ACCENT = ON_ACCENT = LINK = FOCUS = ""
GREEN = WARN = ERROR = DANGER_TEXT = ""
HOVER_BG = SEL_BG = ""

FONT_FAMILIES = ["Noto Sans", "Inter", "Segoe UI", "Cantarell", "Arial"]
MONO_FAMILIES = ["Hack", "JetBrains Mono", "DejaVu Sans Mono", "monospace"]

# Cores dos gráficos de desempenho (mesmas famílias do Monitor do sistema do Plasma)
C_CPU = "#3daee9"
C_MEM = "#9b59b6"
C_DISK = "#27ae60"
C_NET = "#f67400"
C_GPU = "#1abc9c"
C_DISK_W = "#8ed1a8"
C_NET_R = "#fdbc4b"
C_MEM_PARTS = ("#7d3c98", "#a569bd", "#5b2c6f")


def apply(mode: str = "system") -> None:
    """Carrega a paleta pedida nas variáveis do módulo."""
    global MODE, IS_DARK, SOURCE, BG, BG_HEAD, BG_DARK, BG_PANEL, BG_ALT, BG_INPUT, BG_BUTTON, BG_TOOLTIP
    global BORDER, BORDER_INPUT, BORDER_SOFT, TEXT, TEXT_DIM, TEXT_FAINT, TITLE, ACCENT, ON_ACCENT, LINK, FOCUS
    global GREEN, WARN, ERROR, DANGER_TEXT, HOVER_BG, SEL_BG, FONT_FAMILIES, C_CPU, C_DISK_W, C_NET_R
    MODE = mode if mode in dict(THEMES) else "system"
    pal = None
    font = None
    if MODE == "system":
        pal, font = read_kdeglobals()
        if pal is not None:
            SOURCE = "Esquema de cores do KDE"
    if pal is None:
        dark = MODE == "dark" or (MODE == "system" and system_prefers_dark())
        pal = {k: _hex(v) for k, v in (BREEZE_DARK if dark else BREEZE_LIGHT).items()}
        SOURCE = "Breeze Escuro" if dark else "Breeze Claro"
    if font and font not in FONT_FAMILIES[:1]:
        FONT_FAMILIES = [font] + [f for f in FONT_FAMILIES if f != font]

    IS_DARK = luminance(pal["window"]) < 0.5
    BG = pal["window"]
    BG_HEAD = pal["header"]
    BG_DARK = BG_HEAD
    BG_PANEL = pal["view"]
    BG_ALT = pal["view_alt"]
    BG_INPUT = pal["view"]
    BG_BUTTON = pal["button"]
    BG_TOOLTIP = pal["tooltip"]
    TEXT = pal["text"]
    TITLE = pal["text"]
    TEXT_DIM = pal["text_inactive"]
    TEXT_FAINT = mix(pal["text"], pal["window"], 0.6)
    # Contorno dos quadros do Breeze: ~20% do texto sobre o fundo
    BORDER = mix(pal["window"], pal["text"], 0.2 if IS_DARK else 0.22)
    BORDER_INPUT = mix(pal["window"], pal["text"], 0.25)
    BORDER_SOFT = mix(pal["window"], pal["text"], 0.1)
    ACCENT = pal["selection"]
    ON_ACCENT = pal["selection_text"]
    FOCUS = pal["focus"]
    LINK = pal["link"]
    GREEN = pal["positive"]
    WARN = pal["neutral"] if not IS_DARK else mix(pal["neutral"], "#ffffff", 0.15)
    ERROR = pal["negative"]
    DANGER_TEXT = pal["negative"] if not IS_DARK else mix(pal["negative"], "#ffffff", 0.2)
    HOVER_BG = rgba(pal["hover"], 0.2)
    # Seleção opaca (o Qt pinta a área dos ramos da árvore com essa mesma cor)
    SEL_BG = mix(pal["view"], pal["selection"], 0.35 if IS_DARK else 0.25)
    C_CPU = ACCENT
    C_DISK_W = mix(C_DISK, BG_PANEL, 0.45)
    C_NET_R = mix(C_NET, "#ffd27f", 0.5)


def build_palette():
    """QPalette equivalente (para o que o QSS não cobre: diálogos de arquivo, menus nativos...)."""
    from PySide6.QtGui import QColor, QPalette
    p = QPalette()
    roles = {
        QPalette.Window: BG, QPalette.WindowText: TEXT, QPalette.Base: BG_PANEL,
        QPalette.AlternateBase: BG_ALT, QPalette.ToolTipBase: BG_TOOLTIP, QPalette.ToolTipText: TEXT,
        QPalette.PlaceholderText: TEXT_DIM, QPalette.Text: TEXT, QPalette.Button: BG_BUTTON,
        QPalette.ButtonText: TEXT, QPalette.BrightText: ERROR, QPalette.Highlight: ACCENT,
        QPalette.HighlightedText: ON_ACCENT, QPalette.Link: LINK, QPalette.LinkVisited: C_MEM,
        QPalette.Light: mix(BG_BUTTON, "#ffffff", 0.15), QPalette.Midlight: mix(BG_BUTTON, "#ffffff", 0.07),
        QPalette.Mid: BORDER, QPalette.Dark: mix(BG, "#000000", 0.3), QPalette.Shadow: "#000000",
    }
    for role, c in roles.items():
        p.setColor(role, QColor(c))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(TEXT_FAINT))
    return p


apply("dark")   # valores padrão até o app chamar apply() com a preferência salva


# ------------------------------------------------------------------ imagens do QSS
def _img_dir() -> str:
    d = os.path.join(tempfile.gettempdir(), f"taskscope-theme-{os.getuid()}")
    os.makedirs(d, exist_ok=True)
    return d


def _arrow_png(direction: str, color: str | None = None) -> str:
    """Setas (chevron do Breeze) desenhadas em PNG."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
    color = color or TEXT
    path = os.path.join(_img_dir(), f"arrow-{direction}-{color.lstrip('#')}.png")
    if os.path.exists(path):
        return path
    pm = QPixmap(20, 20)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    pts = {"down": [(6, 8), (10, 12), (14, 8)], "up": [(6, 12), (10, 8), (14, 12)],
           "right": [(8, 6), (12, 10), (8, 14)]}[direction]
    pp = QPainterPath(QPointF(*pts[0]))
    for x, y in pts[1:]:
        pp.lineTo(x, y)
    p.drawPath(pp)
    p.end()
    pm.save(path)
    return path


def _check_png(color: str | None = None) -> str:
    """Tique das caixas de seleção, desenhado em PNG."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
    color = color or ON_ACCENT
    path = os.path.join(_img_dir(), f"check-{color.lstrip('#')}.png")
    if os.path.exists(path):
        return path
    pm = QPixmap(30, 30)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 3.4)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    path_ = QPainterPath(QPointF(8, 15.5))
    path_.lineTo(12.5, 20)
    path_.lineTo(22, 10)
    p.drawPath(path_)
    p.end()
    pm.save(path)
    return path


LIST_PT = 10.0   # fonte das listas de processos/serviços (ajustável nas Configurações)


def build_qss(list_pt: float | None = None) -> str:
    global LIST_PT
    if list_pt:
        LIST_PT = float(list_pt)
    lp = LIST_PT
    hp = max(8.0, lp - 1)
    down = _arrow_png("down").replace("\\", "/")
    up = _arrow_png("up").replace("\\", "/")
    check = _check_png().replace("\\", "/")
    right = _arrow_png("right").replace("\\", "/")
    fam = ", ".join(f'"{f}"' for f in FONT_FAMILIES)
    mono = ", ".join(f'"{f}"' for f in MONO_FAMILIES)
    btn_hover = mix(BG_BUTTON, ACCENT, 0.12)
    btn_press = mix(BG_BUTTON, ACCENT, 0.3)
    acc_hover = mix(ACCENT, "#ffffff", 0.12)
    acc_press = mix(ACCENT, "#000000", 0.12)
    neg_hover = mix(ERROR, "#ffffff", 0.12)
    disabled_bg = mix(BG_BUTTON, BG, 0.5)
    menu_bg = mix(BG, BG_PANEL, 0.35) if IS_DARK else BG_PANEL
    sep = BORDER_SOFT
    warn_bg = rgba(WARN, 0.14)
    neg_bg = rgba(ERROR, 0.14)
    pos_bg = rgba(GREEN, 0.16)
    return f"""
* {{ font-family: {fam}; font-size: 10pt; }}
QWidget {{ background: {BG}; color: {TEXT}; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {BG_TOOLTIP}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px 8px; }}

/* ---------- Faixa de cabeçalho (cor "Header" do KDE, contínua como no Plasma 6) ---------- */
#SideHead, #Toolbar {{ background: {BG_HEAD}; border: none; border-bottom: 1px solid {BORDER}; }}
#SideHead QLabel#AppName {{ color: {TEXT}; font-size: 11.5pt; font-weight: 600; }}
#Toolbar QLabel#PageTitle {{ color: {TEXT}; font-size: 13pt; font-weight: 400; }}
#Toolbar QLabel#PageSub {{ color: {TEXT_DIM}; font-size: 8.5pt; }}
#Toolbar QFrame#Sep {{ background: {BORDER}; max-width: 1px; min-width: 1px; }}

/* ---------- Barra lateral (Kirigami / Configurações do sistema do Plasma 6) ---------- */
#SideBar {{ background: {BG}; border-right: 1px solid {BORDER}; }}
#SideBody {{ background: {BG}; }}
#SideBar QPushButton {{ background: transparent; color: {TEXT}; text-align: left; border: 1px solid transparent;
    border-radius: 6px; padding: 0 10px; min-height: 36px; font-size: 10pt; font-weight: 400; }}
#SideBar QPushButton:hover {{ background: {HOVER_BG}; }}
#SideBar QPushButton:checked {{ background: transparent; color: {TEXT}; border-color: transparent; }}
#SideBar QPushButton:checked:hover {{ background: transparent; }}
#SideBar QFrame#NavHighlight {{ background: {SEL_BG}; border: 1px solid {ACCENT}; border-radius: 6px; }}
#SideBar QLabel#SideCaption {{ color: {TEXT_DIM}; font-size: 9pt; font-weight: 600; padding: 10px 10px 4px 10px; }}
#SideBar QFrame#SideSep {{ background: {BORDER_SOFT}; margin: 0 4px; }}
#SideBar QPushButton#DiagBtn[state="warn"] {{ color: {WARN}; }}
#SideBar QPushButton#DiagBtn[state="error"] {{ color: {ERROR}; }}

/* ---------- Faixa de aviso (KMessageWidget) ---------- */
#WarnBand {{ background: {warn_bg}; border: 1px solid {WARN}; border-radius: 6px; margin: 8px 12px; }}
#WarnBand[kind="info"] {{ background: {rgba(ACCENT, 0.12)}; border-color: {ACCENT}; }}
#WarnBand QLabel {{ color: {TEXT}; }}
#WarnBand QPushButton#BandClose {{ background: transparent; border: none; border-radius: 4px; padding: 0; min-height: 0; }}
#WarnBand QPushButton#BandClose:hover {{ background: {HOVER_BG}; }}
QLabel#PageFooter {{ color: {TEXT_DIM}; background: {BG}; border-top: 1px solid {BORDER_SOFT};
    padding: 5px 14px; font-size: 9pt; }}

/* ---------- Campos ---------- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background: {BG_INPUT}; color: {TEXT};
    border: 1px solid {BORDER_INPUT}; border-radius: 5px; padding: 4px 8px; min-height: 22px; }}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {ACCENT}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid {FOCUS}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {TEXT_FAINT}; border-color: {BORDER_SOFT}; }}
QLineEdit#Search {{ padding: 4px 8px; border-radius: 6px; }}
QComboBox {{ background: {BG_BUTTON}; padding-right: 26px; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: top right; }}
QComboBox::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
QComboBox::down-arrow:on {{ image: url({up}); }}
QComboBox QAbstractItemView {{ background: {menu_bg}; border: 1px solid {BORDER}; outline: none; padding: 4px;
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QPlainTextEdit#Console {{ font-family: {mono}; font-size: 9pt; background: {BG_PANEL}; color: {TEXT};
    border: 1px solid {BORDER}; }}

/* ---------- Botões (Breeze) ---------- */
QPushButton {{ background: {BG_BUTTON}; color: {TEXT}; border: 1px solid {BORDER_INPUT}; border-radius: 5px;
    padding: 0 14px; min-height: 30px; }}
QPushButton:hover {{ background: {btn_hover}; border-color: {ACCENT}; }}
QPushButton:pressed, QPushButton:checked {{ background: {btn_press}; border-color: {ACCENT}; }}
QPushButton:focus {{ outline: none; border-color: {FOCUS}; }}
QPushButton:disabled {{ background: {disabled_bg}; color: {TEXT_FAINT}; border-color: {BORDER_SOFT}; }}
QPushButton[kind="green"], QPushButton[kind="blue"] {{ background: {ACCENT}; color: {ON_ACCENT};
    border-color: {ACCENT}; font-weight: 600; }}
QPushButton[kind="green"]:hover, QPushButton[kind="blue"]:hover {{ background: {acc_hover}; border-color: {acc_hover}; }}
QPushButton[kind="green"]:pressed, QPushButton[kind="blue"]:pressed {{ background: {acc_press}; }}
QPushButton[kind="green"]:disabled, QPushButton[kind="blue"]:disabled {{ background: {disabled_bg};
    color: {TEXT_FAINT}; border-color: {BORDER_SOFT}; }}
QPushButton[kind="danger"] {{ background: {ERROR}; color: #ffffff; border-color: {ERROR}; font-weight: 600; }}
QPushButton[kind="danger"]:hover {{ background: {neg_hover}; border-color: {neg_hover}; }}
QPushButton[kind="danger"]:disabled {{ background: {disabled_bg}; color: {TEXT_FAINT}; border-color: {BORDER_SOFT}; }}
QPushButton[kind="cancel"] {{ background: {BG_BUTTON}; color: {TEXT}; }}
QPushButton[kind="tool"] {{ background: transparent; color: {TEXT}; border: 1px solid transparent;
    min-height: 30px; padding: 0 10px; }}
QPushButton[kind="tool"]:hover {{ background: {HOVER_BG}; border-color: {rgba(ACCENT, 0.6)}; }}
QPushButton[kind="tool"]:checked {{ background: {SEL_BG}; border-color: {ACCENT}; }}
QPushButton[kind="tool"]:disabled {{ background: transparent; color: {TEXT_FAINT}; border-color: transparent; }}
QPushButton[kind="pill"] {{ border-radius: 12px; min-height: 24px; max-height: 24px; padding: 0 12px;
    font-size: 9pt; font-weight: 600; background: {pos_bg}; color: {GREEN}; border: 1px solid {GREEN}; }}
QPushButton[kind="pill"][state="warn"] {{ background: {warn_bg}; color: {WARN}; border-color: {WARN}; }}
QPushButton[kind="big"] {{ min-height: 40px; font-size: 11pt; font-weight: 600; }}
QPushButton[kind="side"] {{ min-height: 32px; padding: 0 8px; text-align: left; }}

/* ---------- Listas e tabelas ---------- */
QTreeView, QTableView, QListWidget {{ background: {BG_PANEL}; alternate-background-color: {BG_ALT};
    border: none; border-radius: 0; outline: none; }}
QDialog QTreeView, QDialog QTableView, QDialog QListWidget {{ border: 1px solid {BORDER}; }}
QTreeView, QTableView, QListWidget {{ font-size: {lp}pt; }}
QTreeView::item, QTableView::item {{ padding: {4 if lp >= 11 else 3}px 4px; border: none; }}
QTreeView::item:hover, QTableView::item:hover, QListWidget::item:hover {{ background: {HOVER_BG}; }}
/* Seleção do Breeze (Plasma 6): cor de destaque translúcida, texto normal */
QTreeView::item:selected, QTableView::item:selected, QListWidget::item:selected {{
    background: {SEL_BG}; color: {TEXT}; }}
QTreeView, QTableView, QListWidget {{ selection-background-color: {SEL_BG}; selection-color: {TEXT}; }}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:selected {{ background: {SEL_BG}; }}
QHeaderView {{ background: {BG}; border: none; }}
QHeaderView::section {{ background: {BG}; color: {TEXT}; border: none;
    border-right: 1px solid {BORDER_SOFT}; border-bottom: 1px solid {BORDER}; padding: 4px 8px;
    font-size: {hp}pt; font-weight: 400; }}
QHeaderView::section:hover {{ background: {HOVER_BG}; }}
QHeaderView::down-arrow, QHeaderView::up-arrow {{ width: 0; height: 0; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {rgba(TEXT, 0.3)}; min-height: 30px; border-radius: 3px; margin: 2px 3px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; margin: 1px 2px; border-radius: 4px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {rgba(TEXT, 0.3)}; min-width: 30px; border-radius: 3px; margin: 3px 2px; }}
QScrollBar::handle:horizontal:hover {{ background: {ACCENT}; margin: 2px 1px; border-radius: 4px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

/* ---------- Menus ---------- */
QMenu {{ background: {menu_bg}; border: 1px solid {BORDER}; border-radius: 5px; padding: 4px; }}
QMenu::item {{ padding: 6px 28px 6px 32px; color: {TEXT}; background: transparent; min-width: 190px;
    border-radius: 4px; border: 1px solid transparent; }}
QMenu::item:selected {{ background: {HOVER_BG}; border-color: {rgba(ACCENT, 0.6)}; }}
QMenu::item:disabled {{ color: {TEXT_FAINT}; }}
QMenu::separator {{ height: 1px; background: {sep}; margin: 4px 6px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 8px; border-radius: 3px; }}
QMenu::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; image: url({check}); }}
QMenu::icon {{ left: 8px; }}
QMenu::right-arrow {{ image: url({right}); width: 12px; height: 12px; right: 8px; }}
QLabel#MenuTitle {{ color: {TEXT}; font-weight: 600; font-size: 10pt; padding: 6px 10px 0 10px; background: transparent; }}
QLabel#MenuSub {{ color: {TEXT_DIM}; font-size: 9pt; padding: 0 10px 6px 10px; background: transparent; }}

/* ---------- Caixas de seleção ---------- */
QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; background: {BG_INPUT};
    border: 1px solid {BORDER_INPUT}; border-radius: 3px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; image: url({check}); }}
QRadioButton::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; }}

QLineEdit#CommandLine {{ font-family: {mono}; font-size: 10pt; }}
QCheckBox#DangerCheck {{ color: {DANGER_TEXT}; }}

/* ---------- Barras de uso ---------- */
QProgressBar {{ background: {rgba(TEXT, 0.12)}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QProgressBar[level="high"]::chunk {{ background: {ERROR}; }}

/* ---------- Abas internas (Propriedades) ---------- */
QTabWidget::pane {{ border: 1px solid {BORDER}; background: {BG_PANEL}; top: -1px; border-radius: 0; }}
QTabBar::tab {{ background: transparent; color: {TEXT}; padding: 7px 16px; border: none;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ background: {HOVER_BG}; }}

QLabel#EmptyState {{ color: {TEXT_DIM}; font-size: 12pt; background: transparent; }}

/* ---------- Resumo ao vivo na barra lateral ---------- */
#NavStats {{ background: {BG_PANEL}; border: 1px solid {BORDER_SOFT}; border-radius: 6px; }}
#NavStats QWidget, #NavStats QLabel {{ background: transparent; }}
#NavStats QWidget#NavStatRow:hover {{ background: {HOVER_BG}; border-radius: 4px; }}
#NavStats QLabel#NavStatName {{ color: {TEXT_DIM}; font-size: 9pt; }}
#NavStats QLabel#NavStatValue {{ color: {TEXT}; font-size: 9pt; font-weight: 600; }}
#NavStats QProgressBar {{ max-height: 4px; min-height: 4px; border-radius: 2px; }}
#NavStats QProgressBar::chunk {{ border-radius: 2px; }}
#NavStats QLabel#NavStatFoot {{ color: {TEXT_DIM}; font-size: 8.5pt; }}
#NavStats QProgressBar#UsageBar, #Side QProgressBar#UsageBar {{ background: {rgba(TEXT, 0.14)}; }}
#NavStats QProgressBar#UsageBar::chunk, #Side QProgressBar#UsageBar::chunk {{ background: {ACCENT}; }}
#NavStats QProgressBar#UsageBar[level="high"]::chunk, #Side QProgressBar#UsageBar[level="high"]::chunk {{
    background: {ERROR}; }}

/* ---------- Painel lateral de detalhes ---------- */
#Side QLabel#UsageName {{ color: {TEXT_DIM}; font-size: 9pt; }}
#Side QLabel#UsageValue {{ color: {TEXT}; font-size: 9pt; font-weight: 600; }}
QFrame#InfoCard {{ background: {BG_PANEL}; border: 1px solid {BORDER_SOFT}; border-radius: 6px; }}
QFrame#InfoCard QLabel {{ background: transparent; }}
#Side {{ background: {BG}; border-left: 1px solid {BORDER}; }}
#Side QLabel, #Side QScrollArea, #Side QScrollArea > QWidget > QWidget {{ background: transparent; }}
#Side QLabel#SideTitle {{ color: {TEXT}; font-size: 14pt; font-weight: 400; }}
#Side QLabel#SideSub {{ color: {TEXT_DIM}; }}
QLabel#SectionLabel {{ color: {TEXT}; font-size: 10.5pt; font-weight: 600; padding: 4px 0 0 0; }}
#Side QLabel#SectionLabel {{ font-size: 10pt; }}
#Side QLabel#Key {{ color: {TEXT_DIM}; }}
#Side QLabel#Val {{ color: {TEXT}; }}

/* ---------- Diálogos ---------- */
#DlgHead {{ background: {BG}; border-bottom: 1px solid {BORDER_SOFT}; }}
#DlgHead QLabel#DlgTitle {{ color: {TEXT}; font-size: 13pt; font-weight: 400; }}
#DlgHead QLabel#DlgSub {{ color: {TEXT_DIM}; }}
#DlgFoot {{ background: {BG}; border-top: 1px solid {BORDER_SOFT}; }}
#DlgFoot QPushButton {{ min-width: 96px; }}
QLabel#DlgIcon {{ border-radius: 22px; font-size: 18pt; font-weight: 600; }}
QLabel#DangerText {{ color: {DANGER_TEXT}; }}
QLabel#DlgText {{ color: {TEXT}; font-size: 10.5pt; }}

/* ---------- Desempenho ---------- */
QListWidget#DeviceList {{ background: {BG}; border: none; border-right: 1px solid {BORDER}; padding: 6px; }}
QListWidget#DeviceList::item {{ border: 1px solid transparent; border-radius: 5px; margin: 1px 0; }}
QListWidget#DeviceList::item:hover {{ background: {HOVER_BG}; border-color: {rgba(ACCENT, 0.5)}; }}
QListWidget#DeviceList::item:selected, QListWidget#DeviceList::item:selected:active {{
    background: {SEL_BG}; border-color: {ACCENT}; color: {TEXT}; }}
QLabel#DeviceTitle {{ color: {TEXT}; font-size: 20pt; font-weight: 300; }}
QLabel#DeviceSubtitle {{ color: {TEXT_DIM}; font-size: 11pt; }}
QLabel#ItemTitle {{ color: {TEXT}; font-size: 10.5pt; font-weight: 600; background: transparent; }}
QLabel#ItemLine {{ color: {TEXT_DIM}; font-size: 9pt; background: transparent; }}
QLabel#CoreLabel {{ color: {TEXT_DIM}; font-size: 9pt; }}

/* ---------- Outros ---------- */
QStatusBar {{ background: {BG}; color: {TEXT_DIM}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ background: transparent; color: {TEXT_DIM}; padding: 0 8px; }}
QStatusBar::item {{ border: none; }}
QFrame#Card {{ background: {BG_PANEL}; border: 1px solid {BORDER_SOFT}; border-radius: 6px; }}
QFrame#Card QLabel, QFrame#Card QCheckBox {{ background: transparent; }}
QLabel[kind="dim"] {{ color: {TEXT_DIM}; }}
QLabel[kind="stat"] {{ color: {TEXT}; font-size: 13pt; font-weight: 400; }}
QLabel[kind="statlabel"] {{ color: {TEXT_DIM}; font-size: 9pt; }}
QLabel[kind="kv"] {{ color: {TEXT}; }}
QScrollArea {{ border: none; background: transparent; }}
QFormLayout QLabel {{ color: {TEXT_DIM}; }}
"""


def install(app, mode: str | None = None, list_pt: float | None = None) -> None:
    """Aplica paleta, fonte e folha de estilo ao QApplication."""
    from PySide6.QtGui import QFont
    if mode is not None:
        apply(mode)
    from . import icons
    icons.clear_cache()
    icons.sync_icon_theme()
    f = QFont()
    f.setFamilies(FONT_FAMILIES)
    f.setPointSize(10)
    app.setFont(f)
    app.setPalette(build_palette())
    app.setStyleSheet(build_qss(list_pt))


QSS = ""   # compatibilidade: o QSS real é gerado por build_qss() depois de criar o QApplication
