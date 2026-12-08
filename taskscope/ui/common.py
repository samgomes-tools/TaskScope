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


HEADER_H = 52    # altura comum do cabeçalho da página e do topo da barra lateral (uma faixa contínua)


class PageHeader(QFrame):
    """Cabeçalho da página no estilo do Plasma 6: título à esquerda, ações e busca à direita.

    Quando falta espaço, os botões de ação mostram só o ícone (como a ActionToolBar do Kirigami)."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Toolbar")
        self.setFixedHeight(HEADER_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 10, 0)
        lay.setSpacing(4)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addStretch(1)
        self.title = QLabel(title)
        self.title.setObjectName("PageTitle")
        col.addWidget(self.title)
        self.sub = QLabel(subtitle)
        self.sub.setObjectName("PageSub")
        self.sub.setVisible(bool(subtitle))
        col.addWidget(self.sub)
        col.addStretch(1)
        lay.addLayout(col)
        lay.addStretch(1)
        self.actions_lay = QHBoxLayout()
        self.actions_lay.setSpacing(2)
        lay.addLayout(self.actions_lay)
        self.search_lay = QHBoxLayout()
        self.search_lay.setContentsMargins(8, 0, 0, 0)
        lay.addLayout(self.search_lay)
        self._buttons: list[QPushButton] = []
        self._compact = False

    def add(self, w: QWidget) -> QWidget:
        if isinstance(w, QPushButton):
            if not w.property("kind"):
                w.setProperty("kind", "tool")
            self._buttons.append(w)
        self.actions_lay.addWidget(w)
        return w

    def add_sep(self) -> None:
        f = QFrame()
        f.setObjectName("Sep")
        f.setFixedHeight(22)
        self.actions_lay.addSpacing(6)
        self.actions_lay.addWidget(f)
        self.actions_lay.addSpacing(6)

    def set_search(self, w: QWidget | None) -> None:
        """Coloca o campo de busca (único, da janela) neste cabeçalho."""
        if w is not None:
            self.search_lay.addWidget(w)
            w.show()
        self._fit()

    # ------------------------------------------------------------ só ícones quando falta espaço
    def _set_compact(self, on: bool) -> None:
        if on == self._compact:
            return
        self._compact = on
        for b in self._buttons:
            if hasattr(b, "set_compact") and not b.icon().isNull():
                b.set_compact(on)

    def _measure(self, compact: bool) -> int:
        """Largura do cabeçalho com botões só de ícone (compact) ou com texto.

        Somada item a item a partir das fontes, sem depender do cache de tamanhos do layout."""
        def lay_w(lay) -> int:
            total, n = 0, 0
            for i in range(lay.count()):
                it = lay.itemAt(i)
                w = it.widget()
                if w is not None:
                    if w.isHidden():
                        continue
                    if isinstance(w, QPushButton) and hasattr(w, "full_text") and not w.icon().isNull():
                        if not getattr(w, "_compact", False):        # tamanho real com texto e só ícone
                            w._full_w = w.sizeHint().width()
                        if compact or not w.full_text():
                            bw = w.iconSize().width() + 26
                        else:
                            bw = getattr(w, "_full_w", 0) or (w.iconSize().width() + 34 +
                                                              w.fontMetrics().horizontalAdvance(w.full_text()))
                        total += bw
                    elif isinstance(w, QPushButton):
                        total += w.sizeHint().width()
                    elif compact:
                        total += max(w.minimumSizeHint().width(), w.minimumWidth(), 0)
                    else:                                             # busca com a largura cheia
                        mx = w.maximumWidth()
                        total += mx if mx < 2000 else max(w.sizeHint().width(), w.minimumWidth(), 0)
                elif it.layout() is not None:
                    total += lay_w(it.layout())
                elif it.spacerItem() is not None and not it.expandingDirections():
                    total += it.spacerItem().sizeHint().width()
                n += 1
            m = lay.contentsMargins()
            return total + max(0, n - 1) * max(0, lay.spacing()) + m.left() + m.right()
        return lay_w(self.layout())

    def minimumSizeHint(self):                     # noqa: N802 (API do Qt)
        """Mínimo = versão compacta (só ícones): a janela encolhe sem nada ficar por cima de nada."""
        from PySide6.QtCore import QSize
        return QSize(self._measure(True), HEADER_H)

    def _fit(self) -> None:
        if self.width() > 0:
            self._set_compact(self._measure(False) > self.width())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


def page(widget: QWidget, title: str, subtitle: str = "", margins: bool = False):
    """Monta a página: cabeçalho no topo e conteúdo de ponta a ponta (listas sem moldura, Plasma 6)."""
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
    content.setContentsMargins(*((16, 12, 16, 10) if margins else (0, 0, 0, 0)))
    content.setSpacing(8 if margins else 0)
    body.addLayout(content, 1)
    outer.addLayout(body, 1)
    widget.band = band
    widget.body_row = body
    widget.head = head
    return head, content


def footer(text: str = "") -> QLabel:
    """Linha de status no pé da lista (contagem de itens etc.)."""
    lab = QLabel(text)
    lab.setObjectName("PageFooter")
    return lab


class WarnBand(QFrame):
    """Faixa de mensagem no estilo do KMessageWidget do KDE (contorno colorido, botões à direita).

    kind "warn" (aviso, laranja) ou "info" (cor de destaque). Aparece e some deslizando, como no Plasma 6."""

    def __init__(self, parent=None, kind: str = "warn", closable: bool = False):
        super().__init__(parent)
        self.setObjectName("WarnBand")
        self.setProperty("kind", kind)
        self.kind = kind
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        lay.setSpacing(10)
        self.icon = QLabel()
        lay.addWidget(self.icon, 0, Qt.AlignVCenter)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        lay.addWidget(self.label, 1)
        self.button2 = btn("", "")
        self.button2.hide()
        lay.addWidget(self.button2)
        self.button = btn("", "green" if kind == "warn" else "blue")
        lay.addWidget(self.button)
        self.close_btn = QPushButton()
        self.close_btn.setObjectName("BandClose")
        self.close_btn.setToolTip("Fechar")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setFlat(True)
        self.close_btn.clicked.connect(self.dismiss)
        self.close_btn.setVisible(closable)
        lay.addWidget(self.close_btn, 0, Qt.AlignVCenter)
        self._slot = None
        self._slot2 = None
        self._paint_icons()
        self.hide()

    def _paint_icons(self) -> None:
        color = T.WARN if self.kind == "warn" else T.ACCENT
        self.icon.setPixmap(icons.icon("info", color, 18).pixmap(18, 18))
        self.close_btn.setIcon(icons.icon("end", T.TEXT_DIM, 16))

    @staticmethod
    def _rebind(button, old, new):
        if old:
            try:
                button.clicked.disconnect(old)
            except (RuntimeError, TypeError):
                pass
        if new:
            button.clicked.connect(new)
        return new

    def show_message(self, text: str, button_text: str = "", slot=None,
                     button2_text: str = "", slot2=None) -> None:
        from . import anim
        self.label.setText(text)
        self.button.setVisible(bool(button_text))
        self.button.setText(button_text)
        self._slot = self._rebind(self.button, self._slot, slot)
        self.button2.setVisible(bool(button2_text))
        self.button2.setText(button2_text)
        self._slot2 = self._rebind(self.button2, self._slot2, slot2)
        anim.slide_height(self, True)

    def dismiss(self) -> None:
        from . import anim
        anim.slide_height(self, False)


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
        a = m.addAction(icons.icon("services", BLUE, 16), "Ir para serviço")
        a.setToolTip(unit)              # nome completo só na dica (alguns são enormes)
        m.setToolTipsVisible(True)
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
