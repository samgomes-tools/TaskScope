"""Tema escuro azul (mesmas regras do DiskScope)."""
from __future__ import annotations

import os
import tempfile

# Paleta
BG = "#1b2838"           # janela / diálogos
BG_HEAD = "#171a21"      # cabeçalho
BG_DARK = BG_HEAD
BG_PANEL = "#16202d"     # painéis / listas
BG_ALT = "#1a2533"       # linhas alternadas
BG_INPUT = "#0f1620"
BORDER_INPUT = "#2a3f5a"
BORDER = "#2a3f5a"
TEXT = "#c7d5e0"
TEXT_DIM = "#8f98a0"
TITLE = "#ffffff"
ACCENT = "#66c0f4"
GREEN = "#a4d007"
WARN = "#ffcf6b"
ERROR = "#ff6b6b"
DANGER_TEXT = "#ff8a8a"
FONT_FAMILIES = ["Motiva Sans", "Noto Sans", "Segoe UI", "Cantarell", "Arial"]
MONO_FAMILIES = ["JetBrains Mono", "DejaVu Sans Mono", "monospace"]

# Cores dos gráficos de desempenho
C_CPU = "#66c0f4"
C_MEM = "#b083f0"
C_DISK = "#a4d007"
C_NET = "#e59a3c"
C_GPU = "#3fd0c9"


def _arrow_png(direction: str) -> str:
    """Setas do combobox desenhadas em PNG (triângulos via borda CSS viram quadrados)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPixmap, QPolygonF
    d = os.path.join(tempfile.gettempdir(), f"taskscope-theme-{os.getuid()}")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"arrow-{direction}.png")
    pm = QPixmap(20, 20)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(ACCENT))
    pts = {"down": [(5, 7), (15, 7), (10, 13)], "up": [(5, 13), (15, 13), (10, 7)],
           "right": [(7, 5), (13, 10), (7, 15)]}[direction]
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
    p.end()
    pm.save(path)
    return path


def _check_png() -> str:
    """Tique verde das caixas de seleção, desenhado em PNG."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
    d = os.path.join(tempfile.gettempdir(), f"taskscope-theme-{os.getuid()}")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "check-green.png")
    pm = QPixmap(30, 30)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(GREEN), 4.2)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    path_ = QPainterPath(QPointF(7, 15.5))
    path_.lineTo(12.5, 21)
    path_.lineTo(23, 9)
    p.drawPath(path_)
    p.end()
    pm.save(path)
    return path


LIST_PT = 11.0   # fonte das listas de processos/serviços (ajustável nas Configurações)


def build_qss(list_pt: float | None = None) -> str:
    global LIST_PT
    if list_pt:
        LIST_PT = float(list_pt)
    lp = LIST_PT
    hp = max(8.0, lp - 2)
    down = _arrow_png("down").replace("\\", "/")
    up = _arrow_png("up").replace("\\", "/")
    check = _check_png().replace("\\", "/")
    right = _arrow_png("right").replace("\\", "/")
    fam = ", ".join(f'"{f}"' for f in FONT_FAMILIES)
    mono = ", ".join(f'"{f}"' for f in MONO_FAMILIES)
    return f"""
* {{ font-family: {fam}; font-size: 10pt; }}
QWidget {{ background: {BG}; color: {TEXT}; selection-background-color: #3d6c8d; selection-color: #ffffff; }}
QMainWindow, QDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: #3d4450; color: {TEXT}; border: 1px solid #4e5664; padding: 5px 8px; }}

/* ---------- Cabeçalho ---------- */
#Header {{ background: {BG_HEAD}; border-bottom: 1px solid #0e141b; }}
#Header QLabel#AppName {{ color: {TITLE}; font-size: 15pt; font-weight: 700; letter-spacing: 3px; }}

/* ---------- Barra lateral (navegação, como no Windows) ---------- */
#SideBar {{ background: {BG_HEAD}; border-right: 1px solid #0e141b; }}
#SideBar QPushButton {{ background: transparent; color: #dcdedf; text-align: left; border: none;
    border-left: 3px solid transparent; border-radius: 0; padding: 0 16px; min-height: 46px;
    font-size: 11pt; font-weight: 700; }}
#SideBar QPushButton:hover {{ background: #1f2c3b; color: #ffffff; }}
#SideBar QPushButton:checked {{ color: {ACCENT}; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 #213449, stop:1 {BG_HEAD}); border-left: 3px solid #1a9fff; }}
#SideBar QLabel#SideCaption {{ color: {TEXT_DIM}; font-size: 8pt; font-weight: 700; padding: 10px 18px 4px 18px; }}

/* ---------- Barra de ferramentas da página ---------- */
#Toolbar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #1f2c3b, stop:1 #1b2838);
    border-bottom: 1px solid #0e141b; }}
#Toolbar QLabel#PageTitle {{ color: {TITLE}; font-size: 14pt; font-weight: 300; }}
#Toolbar QLabel#PageSub {{ color: {TEXT_DIM}; font-size: 9pt; }}
#Toolbar QFrame#Sep {{ background: #2a3f5a; max-width: 1px; min-width: 1px; }}

/* ---------- Faixa de aviso ---------- */
#WarnBand {{ background: #3a2f1c; border-bottom: 1px solid #0e141b; }}
#WarnBand QLabel {{ color: {WARN}; font-weight: 600; }}

/* ---------- Campos (retangulares) ---------- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background: {BG_INPUT}; color: {TEXT};
    border: 1px solid {BORDER_INPUT}; border-radius: 0; padding: 4px 8px; min-height: 22px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: #4f5a66; border-color: #232d39; }}
QLineEdit#Search {{ min-width: 380px; padding: 5px 10px; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: top right; }}
QComboBox::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
QComboBox::down-arrow:on {{ image: url({up}); }}
QComboBox QAbstractItemView {{ background: #3d4450; border: 1px solid #4e5664; outline: none;
    selection-background-color: #dcdedf; selection-color: #171a21; }}
QPlainTextEdit#Console {{ font-family: {mono}; font-size: 9pt; background: #0b0f14; color: #a7b6c2;
    border: 1px solid #0e141b; }}

/* ---------- Botões ---------- */
QPushButton {{ background: #2a3f5a; color: {ACCENT}; border: none; border-radius: 3px;
    padding: 0 16px; min-height: 32px; font-weight: 600; }}
QPushButton:hover {{ background: {ACCENT}; color: #ffffff; }}
QPushButton:pressed {{ background: #4a9fd1; }}
QPushButton:focus {{ outline: none; }}
QPushButton:disabled {{ background: #232d39; color: #4f5a66; }}
QPushButton[kind="green"] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #75b022, stop:1 #588a1b);
    color: #ffffff; font-weight: 700; }}
QPushButton[kind="green"]:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8ed629, stop:1 #6aa621); }}
QPushButton[kind="green"]:disabled {{ background: #2e3a25; color: #5d6b4c; }}
QPushButton[kind="blue"] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #47bfff, stop:1 #1a44c2);
    color: #ffffff; font-weight: 700; }}
QPushButton[kind="blue"]:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #66ccff, stop:1 #2a5ae0); }}
QPushButton[kind="blue"]:disabled {{ background: #1f2d45; color: #4f5f7a; }}
QPushButton[kind="danger"] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #c43d3d, stop:1 #8f2424);
    color: #ffffff; font-weight: 700; }}
QPushButton[kind="danger"]:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #e04848, stop:1 #a82c2c); }}
QPushButton[kind="danger"]:disabled {{ background: #3a2526; color: #6b5555; }}
QPushButton[kind="cancel"] {{ background: #3d4450; color: #dcdedf; }}
QPushButton[kind="cancel"]:hover {{ background: #4e5664; color: #ffffff; }}
QPushButton[kind="tool"] {{ background: transparent; color: {TEXT}; min-height: 30px; padding: 0 12px; font-weight: 600; }}
QPushButton[kind="tool"]:hover {{ background: #2a3f5a; color: #ffffff; }}
QPushButton[kind="tool"]:checked {{ background: #2a3f5a; color: {ACCENT}; }}
QPushButton[kind="tool"]:disabled {{ background: transparent; color: #4f5a66; }}
QPushButton[kind="pill"] {{ border-radius: 13px; min-height: 26px; max-height: 26px; padding: 0 14px;
    font-size: 9pt; font-weight: 700; background: #1f3a20; color: {GREEN}; }}
QPushButton[kind="pill"]:hover {{ background: #27492a; color: {GREEN}; }}
QPushButton[kind="pill"][state="warn"] {{ background: #3a2f1c; color: {WARN}; }}
QPushButton[kind="pill"][state="warn"]:hover {{ background: #4a3c22; color: {WARN}; }}
QPushButton[kind="big"] {{ min-height: 46px; font-size: 11.5pt; font-weight: 700; letter-spacing: 1px; }}
QPushButton[kind="side"] {{ min-height: 34px; padding: 0 8px; }}

/* ---------- Listas e tabelas ---------- */
QTreeView, QTableView, QListWidget {{ background: {BG_PANEL}; alternate-background-color: {BG_ALT};
    border: 1px solid #0e141b; outline: none; }}
QTreeView, QTableView, QListWidget {{ font-size: {lp}pt; }}
QTreeView::item, QTableView::item {{ padding: {4 if lp >= 11 else 3}px 4px; border: none; }}
QTreeView::item:hover, QTableView::item:hover, QListWidget::item:hover {{ background: #223246; }}
QTreeView::item:selected, QTableView::item:selected {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #3d6c8d, stop:1 #2a475e); color: #ffffff; }}
QTreeView::branch:selected {{ background: #3d6c8d; }}
QListWidget::item:selected {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #3d6c8d, stop:1 #2a475e); color: #ffffff; }}
QTreeView::branch:selected {{ background: #3d6c8d; }}
QHeaderView {{ background: #1f2c3b; border: none; }}
QHeaderView::section {{ background: #1f2c3b; color: {TEXT_DIM}; border: none;
    border-right: 1px solid #16202d; border-bottom: 1px solid #0e141b; padding: 5px 8px;
    font-size: {hp}pt; font-weight: 700; }}
QHeaderView::section:hover {{ color: #ffffff; background: #24354a; }}
QHeaderView::down-arrow, QHeaderView::up-arrow {{ width: 0; height: 0; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #3d4b5c; min-height: 30px; border-radius: 4px; margin: 1px 2px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: #3d4b5c; min-width: 30px; border-radius: 4px; margin: 2px 1px; }}
QScrollBar::handle:horizontal:hover {{ background: {ACCENT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

/* ---------- Menus ---------- */
QMenu {{ background: #1e2937; border: 1px solid #3d4b5c; padding: 6px 0; }}
QMenu::item {{ padding: 7px 34px 7px 34px; color: #dcdedf; background: transparent; min-width: 190px; }}
QMenu::item:selected {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #3d6c8d, stop:1 #2a475e);
    color: #ffffff; }}
QMenu::item:disabled {{ color: #59636e; }}
QMenu::separator {{ height: 1px; background: #2f3d4f; margin: 5px 12px; }}
QMenu::indicator {{ width: 15px; height: 15px; left: 10px; }}
QMenu::indicator:checked {{ background: #16240f; border: 1px solid {GREEN}; image: url({check}); }}
QMenu::icon {{ left: 10px; }}
QMenu::right-arrow {{ image: url({right}); width: 12px; height: 12px; right: 8px; }}
QLabel#MenuTitle {{ color: #ffffff; font-weight: 700; font-size: 10.5pt; padding: 6px 14px 0 14px; background: transparent; }}
QLabel#MenuSub {{ color: {TEXT_DIM}; font-size: 9pt; padding: 0 14px 6px 14px; background: transparent; }}

/* ---------- Caixas de seleção ---------- */
QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 17px; height: 17px; background: {BG_INPUT};
    border: 1px solid {BORDER_INPUT}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: #16240f; border: 1px solid {GREEN}; image: url({check}); }}
QCheckBox::indicator:checked:hover {{ border-color: #c3f02a; }}
QRadioButton::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; }}

/* ---------- Botão Configurações no cabeçalho ---------- */
QPushButton#SettingsBtn {{ background: #2a3f5a; color: #c7d5e0; border: none; border-radius: 3px;
    min-height: 32px; padding: 0 16px; font-weight: 600; }}
QPushButton#SettingsBtn:hover {{ background: #3d5a7d; color: #ffffff; }}
QPushButton#SettingsBtn:checked {{ background: {ACCENT}; color: #ffffff; }}
QPushButton#DiagBtn {{ background: #2a3f5a; color: #c7d5e0; border: none; border-radius: 3px;
    min-height: 32px; padding: 0 16px; font-weight: 600; }}
QPushButton#DiagBtn:hover {{ background: #3d5a7d; color: #ffffff; }}
QPushButton#DiagBtn[state="warn"] {{ background: #3a2f1c; color: #ffcf6b; }}
QPushButton#DiagBtn[state="warn"]:hover {{ background: #4a3c22; }}
QPushButton#DiagBtn[state="error"] {{ background: #3d1e22; color: #ff6b6b; }}
QPushButton#DiagBtn[state="error"]:hover {{ background: #4d262b; }}
QLineEdit#CommandLine {{ font-family: {mono}; font-size: 10pt; background: #0b0f14; color: #a7b6c2; }}
QCheckBox#DangerCheck {{ color: {DANGER_TEXT}; }}

/* ---------- Barras de uso ---------- */
QProgressBar {{ background: {BG_INPUT}; border: none; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #47bfff, stop:1 #1a44c2); }}
QProgressBar[level="high"]::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff6b6b, stop:1 #c43d3d); }}

/* ---------- Abas internas (Propriedades) ---------- */
QTabWidget::pane {{ border: 1px solid #0e141b; background: {BG_PANEL}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: #dcdedf; padding: 8px 16px; border: none;
    border-bottom: 3px solid transparent; font-weight: 700; }}
QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 3px solid #1a9fff; }}
QTabBar::tab:hover {{ color: #ffffff; }}

/* ---------- Painel lateral de detalhes ---------- */
QLabel#EmptyState {{ color: {TEXT_DIM}; font-size: 12pt; background: transparent; }}

/* ---------- Resumo ao vivo na barra lateral ---------- */
#NavStats {{ background: transparent; border-top: 1px solid #0e141b; }}
#NavStats QWidget, #NavStats QLabel {{ background: transparent; }}
#NavStats QProgressBar#UsageBar, #Side QProgressBar#UsageBar {{ background: #0b1118; border: none; }}
#NavStats QLabel#NavStatName {{ color: {TEXT_DIM}; font-size: 8.5pt; font-weight: 700; }}
#NavStats QLabel#NavStatValue {{ color: #ffffff; font-size: 9pt; font-weight: 600; }}
#NavStats QProgressBar {{ max-height: 4px; min-height: 4px; }}
#NavStats QLabel#NavStatFoot {{ color: {TEXT_DIM}; font-size: 8.5pt; }}

/* ---------- Barras de uso no painel lateral ---------- */
#Side QLabel#UsageName {{ color: {TEXT_DIM}; font-size: 9pt; }}
#Side QLabel#UsageValue {{ color: #ffffff; font-size: 9pt; font-weight: 600; }}

QFrame#InfoCard {{ background: #16202d; border: 1px solid #2a3f5a; }}
QFrame#InfoCard QLabel {{ background: transparent; }}

#Side {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #213449, stop:0.35 #1b2838, stop:1 #1b2838);
    border-left: 1px solid #0e141b; }}
#Side QWidget {{ background: transparent; }}
#Side QLabel#SideTitle {{ color: {TITLE}; font-size: 17pt; font-weight: 300; }}
#Side QLabel#SideSub {{ color: {TEXT_DIM}; }}
#Side QLabel#SectionLabel, QLabel#SectionLabel {{ color: {ACCENT}; font-size: 9pt; font-weight: 700; }}
#Side QLabel#Key {{ color: {TEXT_DIM}; }}
#Side QLabel#Val {{ color: {TEXT}; }}
#Side QPushButton {{ background: #2a3f5a; }}
#Side QPushButton:hover {{ background: {ACCENT}; }}
#Side QPushButton[kind="danger"] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #c43d3d, stop:1 #8f2424); }}
#Side QPushButton[kind="danger"]:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #e04848, stop:1 #a82c2c); }}
#Side QPushButton:disabled {{ background: #232d39; color: #4f5a66; }}

/* ---------- Diálogos ---------- */
#DlgHead {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2a475e, stop:1 #1b2838); }}
#DlgHead QLabel#DlgTitle {{ color: #ffffff; font-size: 13pt; font-weight: 700; letter-spacing: 1.5px; }}
#DlgHead QLabel#DlgSub {{ color: {TEXT_DIM}; }}
#DlgFoot {{ background: #171f2b; border-top: 1px solid #0e141b; }}
#DlgFoot QPushButton {{ min-width: 120px; }}
QLabel#DlgIcon {{ border-radius: 22px; font-size: 20pt; font-weight: 700; }}
QLabel#DangerText {{ color: {DANGER_TEXT}; }}

/* ---------- Outros ---------- */
QStatusBar {{ background: {BG_HEAD}; color: {TEXT_DIM}; border-top: 1px solid #0e141b; }}
QStatusBar QLabel {{ background: transparent; color: {TEXT_DIM}; padding: 0 8px; }}
QStatusBar::item {{ border: none; }}
QFrame#Card {{ background: {BG_PANEL}; border: 1px solid #0e141b; }}
QLabel[kind="dim"] {{ color: {TEXT_DIM}; }}
QLabel[kind="stat"] {{ color: #ffffff; font-size: 13pt; font-weight: 600; }}
QLabel[kind="statlabel"] {{ color: {TEXT_DIM}; font-size: 9pt; }}
QLabel[kind="kv"] {{ color: {TEXT}; }}
QScrollArea {{ border: none; background: transparent; }}
QFormLayout QLabel {{ color: {TEXT_DIM}; }}
"""


QSS = ""   # compatibilidade: o QSS real é gerado por build_qss() depois de criar o QApplication
