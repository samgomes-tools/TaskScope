"""Peças compartilhadas da interface: cabeçalho de página, confirmações, menu de processo."""
from __future__ import annotations

import os
import urllib.parse

import psutil
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
                               QVBoxLayout, QWidget)

from ..core import actions as A
from ..core.util import open_path
from . import icons
from .kit import ask, btn, message
from . import theme as T


def button(text: str, kind: str = "", icon_name: str = "", tip: str = "") -> QPushButton:
    kind = {"red": "danger", "flat": "tool"}.get(kind, kind)
    b = btn(text, kind, tip=tip)
    if icon_name:
        set_button_icon(b, icon_name)
    return b


def set_button_icon(b: QPushButton, icon_name: str) -> None:
    """Ícone do botão na cor certa para o tipo (texto normal, ou branco sobre destaque/negativo)."""
    b.setProperty("icon_name", icon_name)
    if hasattr(b, "refresh_icon"):
        b.refresh_icon()


class PageHeader(QFrame):
    """Barra de ferramentas da página: título à esquerda, botões "tool" à direita."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Toolbar")
        self.setMinimumHeight(54)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 6, 12, 6)
        lay.setSpacing(4)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("PageTitle")
        col.addWidget(self.title)
        self.sub = QLabel(subtitle)
        self.sub.setObjectName("PageSub")
        self.sub.setVisible(bool(subtitle))
        col.addWidget(self.sub)
        lay.addLayout(col)
        lay.addStretch(1)
        self.actions_lay = QHBoxLayout()
        self.actions_lay.setSpacing(2)
        lay.addLayout(self.actions_lay)

    def add(self, w: QWidget) -> QWidget:
        if isinstance(w, QPushButton) and not w.property("kind"):
            w.setProperty("kind", "tool")
        self.actions_lay.addWidget(w)
        return w

    def add_sep(self) -> None:
        f = QFrame()
        f.setObjectName("Sep")
        f.setFixedHeight(22)
        self.actions_lay.addSpacing(6)
        self.actions_lay.addWidget(f)
        self.actions_lay.addSpacing(6)


def page(widget: QWidget, title: str, subtitle: str = ""):
    """Monta a página: barra de ferramentas no topo e área de conteúdo com margens."""
    outer = QVBoxLayout(widget)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    head = PageHeader(title, subtitle)
    outer.addWidget(head)
    band = WarnBand()
    outer.addWidget(band)
    body = QHBoxLayout()
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(0)
    content = QVBoxLayout()
    content.setContentsMargins(14, 12, 14, 10)
    content.setSpacing(8)
    body.addLayout(content, 1)
    outer.addLayout(body, 1)
    widget.band = band
    widget.body_row = body
    return head, content


class WarnBand(QFrame):
    """Faixa de aviso no estilo do KMessageWidget do KDE (contorno na cor de aviso, botão à direita)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("WarnBand")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.icon.setPixmap(icons.icon("info", T.WARN, 18).pixmap(18, 18))
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        lay.addWidget(self.label, 1)
        self.button = btn("", "green")
        lay.addWidget(self.button)
        self._slot = None
        self.hide()

    def show_message(self, text: str, button_text: str = "", slot=None) -> None:
        self.label.setText(text)
        if self._slot:
            try:
                self.button.clicked.disconnect(self._slot)
            except (RuntimeError, TypeError):
                pass
        self._slot = slot
        self.button.setVisible(bool(button_text))
        self.button.setText(button_text)
        if slot:
            self.button.clicked.connect(slot)
        self.show()


def confirm(parent, title: str, text: str, ok: str = "Sim", danger: bool = False,
            danger_text: str = "", check: str = "") -> bool:
    return ask(parent, title, text, ok, danger, danger_text, check)


def show_errors(parent, errors: list[str], title: str = "TaskScope") -> None:
    errors = [e for e in errors if e]
    if errors:
        message(parent, "Não foi possível concluir a ação.", title, "error",
                "\n".join(dict.fromkeys(errors))[:2000])


def info(parent, text: str, title: str = "TaskScope") -> None:
    message(parent, text, title, "info")


def process_menu(win, pids: list[int], primary: int, label: str = "", is_group: bool = False) -> QMenu:
    """Menu de contexto de processo (usado em Processos, Detalhes e Usuários)."""
    m = QMenu(win)
    alive = [p for p in pids if psutil.pid_exists(p)]
    try:
        proc = psutil.Process(primary)
        status = proc.status()
        nice = proc.nice()
        exe = proc.exe()
    except psutil.Error:
        status, nice, exe = "", 0, ""

    def do(fn, *args, ask: str = "", check: str = "", force: bool = False):
        def run():
            if ask and (win.settings.confirm_end or force) and not confirm(
                    win, "Finalizar processo", ask, "Finalizar", True,
                    "Dados não salvos nesse programa serão perdidos.", check):
                return
            show_errors(win, fn(*args) or [])
            win.request_refresh()
        return run

    name = label or (psutil.Process(primary).name() if psutil.pid_exists(primary) else str(primary))
    # Cabeçalho do menu: nome e PID do item clicado
    from PySide6.QtWidgets import QWidgetAction
    head = QWidget()
    hl = QVBoxLayout(head)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(0)
    t = QLabel(name if len(name) <= 40 else name[:39] + "…")
    t.setObjectName("MenuTitle")
    sub = f"PID {primary}" + (f" · {len(alive)} processos" if len(alive) > 1 else "")
    st = QLabel(sub)
    st.setObjectName("MenuSub")
    hl.addWidget(t)
    hl.addWidget(st)
    wa = QWidgetAction(m)
    wa.setDefaultWidget(head)
    wa.setEnabled(False)
    m.addAction(wa)
    m.addSeparator()
    RED, BLUE, GREEN, GRAY = T.ERROR, T.TEXT, T.GREEN, T.TEXT
    a = m.addAction(icons.icon("end", RED, 16), "Finalizar tarefa")
    a.setShortcut(QKeySequence("Del"))
    a.setShortcutVisibleInContextMenu(True)
    a.triggered.connect(do(A.end_task, alive, False, ask=f"Finalizar \"{name}\"?"))
    a = m.addAction(icons.icon("tree", RED, 16), "Finalizar árvore de processos")
    a.triggered.connect(do(lambda: sum((A.end_tree(p) for p in alive), []),
                           ask=f"Finalizar \"{name}\" e todos os processos filhos?",
                           check="Entendo que todos os processos filhos também serão fechados", force=True))
    a = m.addAction(icons.icon("bolt", RED, 16), "Forçar finalização (SIGKILL)")
    a.triggered.connect(do(A.end_task, alive, True,
                           ask=f"Forçar a finalização de \"{name}\" (SIGKILL)?",
                           check="Entendo que o processo será encerrado na hora, sem salvar nada", force=True))
    m.addSeparator()
    eff = A.is_efficiency(primary)
    a = m.addAction(icons.icon("leaf", GREEN, 16), "Modo de eficiência")
    a.setCheckable(True)
    a.setChecked(eff)
    a.triggered.connect(do(A.efficiency, alive, not eff))
    if status == psutil.STATUS_STOPPED:
        a = m.addAction(icons.icon("play", GREEN, 16), "Retomar processo")
        a.triggered.connect(do(A.resume, alive))
    else:
        a = m.addAction(icons.icon("pause", T.WARN, 16), "Suspender processo")
        a.triggered.connect(do(A.suspend, alive))
    pm = m.addMenu(icons.icon("prio", BLUE, 16), "Definir prioridade")
    cur = A.priority_label(nice)
    for label_p, value in A.PRIORITIES:
        act = pm.addAction(label_p)
        act.setCheckable(True)
        act.setChecked(label_p == cur and value is not None)
        if value is None:
            act.triggered.connect(do(A.set_realtime, alive))
        else:
            act.triggered.connect(do(A.set_nice, alive, value))
    a = m.addAction(icons.icon("chip", BLUE, 16), "Definir afinidade…")
    a.triggered.connect(lambda: win.open_affinity(alive, name))
    m.addSeparator()
    if A.gcore_available():
        a = m.addAction(icons.icon("save", GRAY, 16), "Criar arquivo de despejo")
        a.triggered.connect(lambda: _dump(win, primary))
    if not is_group or len(alive) == 1:
        a = m.addAction(icons.icon("details", T.TEXT, 16), "Ir para detalhes")
        a.triggered.connect(lambda: win.goto_details(primary))
    unit, user = A.systemd_unit_of(primary)
    if unit:
        a = m.addAction(icons.icon("services", BLUE, 16), f"Ir para o serviço ({unit})")
        a.triggered.connect(lambda: win.goto_service(unit, user))
    a = m.addAction(icons.icon("folder", T.TEXT, 16), "Abrir local do arquivo")
    a.setEnabled(bool(exe))
    a.triggered.connect(lambda: open_path(os.path.dirname(exe)))
    a = m.addAction(icons.icon("search", T.TEXT, 16), "Pesquisar online")
    a.triggered.connect(lambda: open_path("https://duckduckgo.com/?q=" +
                                          urllib.parse.quote(f"{name} linux processo")))
    m.addSeparator()
    a = m.addAction(icons.icon("info", T.TEXT, 16), "Propriedades")
    a.triggered.connect(lambda: win.open_properties(primary))
    if not alive:
        for act in m.actions():
            act.setEnabled(False)
        st.setText(f"PID {primary} · o processo foi encerrado")
    m.aboutToHide.connect(win.request_refresh)
    return m


def _dump(win, pid: int) -> None:
    d = QFileDialog.getExistingDirectory(win, "Salvar arquivo de despejo em", os.path.expanduser("~"))
    if not d:
        return
    try:
        path = A.create_dump(pid, d)
        info(win, f"Arquivo de despejo criado:\n{path}")
    except A.ActionError as e:
        show_errors(win, [str(e)])


_HEAT: dict[int, object] = {}


def heat(value: float, scale: float):
    """Cor de fundo pela carga (cor de destaque → laranja), em 50 faixas pré-calculadas."""
    t = max(0.0, min(1.0, (value or 0) / scale)) if scale else 0
    if t <= 0.002:
        return None
    step = int(t * 50)
    c = _HEAT.get((T.ACCENT, step))
    if c is None:
        from PySide6.QtGui import QColor
        tt = step / 50
        if tt < 0.6:
            c = QColor(T.ACCENT)
            c.setAlpha(int(18 + tt * 120))
        else:
            c = QColor(T.C_NET)
            c.setAlpha(int(50 + (tt - 0.6) * 190))
        _HEAT[(T.ACCENT, step)] = c
    return c


def make_action(parent, text: str, cb, checkable=False, checked=False) -> QAction:
    a = QAction(text, parent)
    a.setCheckable(checkable)
    a.setChecked(checked)
    a.triggered.connect(cb)
    return a
