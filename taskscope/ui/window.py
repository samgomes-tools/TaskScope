"""Janela principal do TaskScope."""
from __future__ import annotations

import time

from PySide6.QtCore import QMetaObject, QObject, QSettings, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QProgressBar, QGridLayout, QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QPushButton, QStackedWidget,
                               QStatusBar, QVBoxLayout, QWidget)

from .. import __version__
from ..core.collector import Sampler
from ..core.util import RootShell, fmt_bits, fmt_pct
from . import anim, icons
from . import theme as T
from .common import HEADER_H, WarnBand, page, button
from .kit import btn, repolish
from .dialogs import AffinityDialog, ProcessProperties, RunTaskDialog
from .tab_others import DetailsTab, ServicesTab, StartupTab, UsersTab
from .tab_performance import PerformanceTab
from .tab_processes import ProcessesTab
from . import update as UPD

SPEEDS = [("Alta (0,5 s)", 0.5), ("Normal (1 s)", 1.0), ("Baixa (4 s)", 4.0), ("Pausada", 0.0)]
PAGES = [("processes", "Processos"), ("performance", "Desempenho"),
         ("startup", "Inicialização"), ("users", "Usuários"), ("details", "Detalhes"),
         ("services", "Serviços")]


class Settings:
    def __init__(self):
        s = QSettings()
        self.speed = float(s.value("speed", 1.0))
        self.start_page = int(s.value("start_page", 0))
        self.always_on_top = s.value("always_on_top", "false") == "true"
        self.confirm_end = s.value("confirm_end", "true") == "true"
        self.show_kernel = s.value("show_kernel", "true") == "true"
        self.show_system_users = s.value("show_system_users", "false") == "true"
        self.gpu_per_process = s.value("gpu_per_process", "true") == "true"
        self.net_per_process = s.value("net_per_process", "true") == "true"
        self.list_pt = float(s.value("list_pt", 10.0))
        self.theme = str(s.value("theme", "system"))
        self.animations = s.value("animations", "true") == "true"

    def save(self):
        s = QSettings()
        for k in ("speed", "start_page", "list_pt", "theme"):
            s.setValue(k, getattr(self, k))
        for k in ("always_on_top", "confirm_end", "show_kernel", "show_system_users",
                  "gpu_per_process", "net_per_process", "animations"):
            s.setValue(k, "true" if getattr(self, k) else "false")


class Worker(QObject):
    snapshot = Signal(object)

    def __init__(self, sampler: Sampler):
        super().__init__()
        self.sampler = sampler
        self.timer = None
        self.interval = 1.0

    @Slot()
    def start(self):
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.tick()
        self.set_interval(self.interval)

    @Slot(float)
    def set_interval(self, sec: float):
        self.interval = sec
        if self.timer is None:
            return
        if sec <= 0:
            self.timer.stop()
        else:
            self.timer.start(int(sec * 1000))

    @Slot()
    def stop(self):
        if self.timer is not None:
            self.timer.stop()
            self.timer.deleteLater()
            self.timer = None

    @Slot()
    def tick(self):
        try:
            self.snapshot.emit(self.sampler.sample())
        except Exception as e:      # nunca derruba a coleta
            import traceback
            traceback.print_exc()


class SettingsTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        st = win.settings
        _head, outer = page(self, "Configurações")
        # Conteúdo centralizado e com largura limitada, como nos módulos das Configurações do Plasma
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(20, 16, 20, 16)
        col = QWidget()
        col.setMaximumWidth(780)
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        hl.addStretch(1)
        hl.addWidget(col, 100)
        hl.addStretch(1)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)

        forms: list[QFormLayout] = []

        def section(title: str) -> QFormLayout:
            sec = QLabel(title)
            sec.setObjectName("SectionLabel")
            lay.addWidget(sec)
            card = QFrame()
            card.setObjectName("Card")
            f = QFormLayout(card)
            f.setContentsMargins(20, 16, 20, 16)
            f.setHorizontalSpacing(14)
            f.setVerticalSpacing(10)
            f.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
            f.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
            lay.addWidget(card)
            lay.addSpacing(8)
            forms.append(f)
            return f

        f = section("Aparência")
        self.theme = QComboBox()
        for key, label in T.THEMES:
            self.theme.addItem(label, key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(st.theme)))
        self.theme.currentIndexChanged.connect(lambda i: win.set_theme(self.theme.itemData(i)))
        f.addRow("Tema:", self.theme)
        src = QLabel(f"Em uso: {T.SOURCE}" + (" (lido de ~/.config/kdeglobals)" if T.SOURCE.startswith("Esquema")
                                              else ""))
        src.setProperty("kind", "dim")
        f.addRow("", src)
        self.font_size = QComboBox()
        sizes = [("Pequena (9 pt)", 9.0), ("Padrão do KDE (10 pt)", 10.0), ("Média (11 pt)", 11.0),
                 ("Grande (12 pt)", 12.0), ("Muito grande (13 pt)", 13.0)]
        for label, v in sizes:
            self.font_size.addItem(label, v)
        self.font_size.setCurrentIndex(next((i for i, (_l, v) in enumerate(sizes) if v == st.list_pt), 1))
        self.font_size.currentIndexChanged.connect(lambda i: win.set_list_font(sizes[i][1]))
        f.addRow("Tamanho da fonte das listas:", self.font_size)
        self.anim_chk = QCheckBox("Animações (seguem a velocidade definida no Plasma)")
        self.anim_chk.setChecked(st.animations)
        self.anim_chk.toggled.connect(lambda on: (self._set("animations", on), setattr(anim, "ENABLED", on)))
        f.addRow("", self.anim_chk)
        f = section("Atualização e comportamento")
        self.speed = QComboBox()
        for label, v in SPEEDS:
            self.speed.addItem(label, v)
        self.speed.setCurrentIndex(next((i for i, (_l, v) in enumerate(SPEEDS) if v == st.speed), 1))
        self.speed.currentIndexChanged.connect(lambda i: win.set_speed(SPEEDS[i][1]))
        f.addRow("Velocidade de atualização em tempo real:", self.speed)
        self.page = QComboBox()
        for _k, label in PAGES:
            self.page.addItem(label)
        self.page.setCurrentIndex(st.start_page)
        self.page.currentIndexChanged.connect(lambda i: self._set("start_page", i))
        f.addRow("Página inicial padrão:", self.page)

        def chk(text, attr, cb=None):
            c = QCheckBox(text)
            c.setChecked(getattr(st, attr))
            c.toggled.connect(lambda on: (self._set(attr, on), cb(on) if cb else None))
            f.addRow("", c)
        chk("Sempre visível (acima das outras janelas)", "always_on_top", win.set_on_top)
        chk("Pedir confirmação antes de finalizar processos", "confirm_end")
        chk("Mostrar threads do kernel", "show_kernel", lambda on: setattr(win.sampler, "show_kernel", on))
        chk("Mostrar contas de sistema na aba Usuários", "show_system_users")
        chk("Medir uso de GPU por processo", "gpu_per_process",
            lambda on: setattr(win.sampler, "gpu_per_process", on))
        chk("Medir uso de rede por processo (conexões TCP)", "net_per_process",
            lambda on: setattr(win.sampler, "net_per_process", on))
        # Mesma largura de rótulo em todas as seções: os campos ficam alinhados numa coluna só
        labels = [f.itemAt(r, QFormLayout.LabelRole).widget() for f in forms for r in range(f.rowCount())
                  if f.itemAt(r, QFormLayout.LabelRole) is not None]
        width = max((lab.sizeHint().width() for lab in labels if lab is not None), default=0)
        for lab in labels:
            if lab is not None:
                lab.setMinimumWidth(width)
                lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for combo in (self.theme, self.font_size, self.speed, self.page):
            combo.setMinimumWidth(260)
        sec2 = QLabel("Sobre")
        sec2.setObjectName("SectionLabel")
        lay.addWidget(sec2)
        about = QFrame()
        about.setObjectName("Card")
        al = QVBoxLayout(about)
        al.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout()
        top.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icons.app_icon().pixmap(40, 40))
        top.addWidget(logo)
        name = QLabel(f"<span style='font-size:13pt'>TaskScope</span> "
                      f"<span style='color:{T.TEXT_DIM}'>{__version__}</span>")
        top.addWidget(name, 1)
        al.addLayout(top)
        al.addWidget(QLabel("Gerenciador de tarefas para Linux — por Samuel Gomes"))
        hint = QLabel("Dica: para abrir com Ctrl+Shift+Esc, crie um atalho global nas configurações "
                      "do seu ambiente (no KDE: Configurações do sistema → Atalhos → Adicionar comando) "
                      "apontando para o AppImage.")
        hint.setWordWrap(True)
        hint.setProperty("kind", "dim")
        al.addWidget(hint)
        sep = QFrame()
        sep.setObjectName("SideSep")
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {T.BORDER_SOFT};")
        al.addSpacing(4)
        al.addWidget(sep)
        al.addSpacing(4)
        urow = QHBoxLayout()
        urow.setSpacing(10)
        self.update_status = QLabel("")
        self.update_status.setWordWrap(True)
        urow.addWidget(self.update_status, 1)
        self.update_btn = button("Verificar atualizações", "", "refresh")
        self.update_btn.clicked.connect(self._check_updates)
        urow.addWidget(self.update_btn)
        al.addLayout(urow)
        self.auto_update = QCheckBox("Verificar atualizações automaticamente no GitHub")
        self.auto_update.setChecked(UPD.UpdateManager.auto_enabled())
        self.auto_update.setEnabled(not UPD.disabled_by_env())
        self.auto_update.toggled.connect(self._toggle_auto_update)
        al.addWidget(self.auto_update)
        self._update_found = None
        self._show_last_check()
        lay.addWidget(about)
        lay.addStretch(1)

    # -------- atualizações
    def _show_last_check(self) -> None:
        t = UPD.UpdateManager.last_check()
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(t)) if t else "nunca"
        self.update_status.setText(f"<span style='color:{T.TEXT_DIM}'>Última verificação: {when}</span>")

    def _check_updates(self) -> None:
        if self._update_found is not None:
            UPD.show_update_dialog(self.win, self._update_found, self.win.updates)
            return
        self.update_btn.setEnabled(False)
        self.update_status.setText("Verificando no GitHub…")
        self.win.updates.check(manual=True)

    def _toggle_auto_update(self, on: bool) -> None:
        UPD.UpdateManager.set_auto(on)
        if on:
            self.win.updates.start_auto()
        else:
            self.win.updates.timer.stop()

    def on_update_found(self, rel) -> None:
        self._update_found = rel
        self.update_btn.setEnabled(True)
        self.update_btn.setText(f"Atualizar para {rel.version}")
        self.update_status.setText(f"<b style='color:{T.ACCENT}'>Nova versão disponível: {rel.version}</b>")

    def on_up_to_date(self, rel) -> None:
        self._update_found = None
        self.update_btn.setEnabled(True)
        self.update_btn.setText("Verificar atualizações")
        self.update_status.setText(f"<span style='color:{T.GREEN}'>✓</span> Você está usando a versão mais recente "
                                   f"({UPD.U.current_version()}).")

    def on_update_failed(self, msg: str) -> None:
        self.update_btn.setEnabled(True)
        self.update_status.setText(f"<span style='color:{T.WARN}'>Não foi possível verificar:</span> {msg}")

    def _set(self, attr, value):
        setattr(self.win.settings, attr, value)
        self.win.settings.save()


_WINDOWS: list = []     # mantém viva a janela recriada ao trocar de tema


class MainWindow(QMainWindow):
    request_tick = Signal()
    interval_changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("TaskScope — Gerenciador de Tarefas")
        self.setWindowIcon(icons.app_icon())
        self.settings = Settings()
        anim.ENABLED = self.settings.animations
        self.sampler = Sampler()
        self.sampler.show_kernel = self.settings.show_kernel
        self.sampler.gpu_per_process = self.settings.gpu_per_process
        self.sampler.net_per_process = self.settings.net_per_process
        self.last = None
        self._svc_t = 0.0

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._build_search()
        root.addWidget(self._sidebar())
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        root.addLayout(right, 1)
        self.stack = anim.AnimatedStack()
        right.addWidget(self.stack, 1)
        self.update_band = WarnBand(kind="info", closable=True)
        right.addWidget(self.update_band)
        self.pause_band = WarnBand()
        right.addWidget(self.pause_band)

        self.processes = ProcessesTab(self)
        self.performance = PerformanceTab(self)
        self.startup = StartupTab(self)
        self.users = UsersTab(self)
        self.details = DetailsTab(self)
        self.services = ServicesTab(self)
        self.settings_tab = SettingsTab(self)
        self.pages = [self.processes, self.performance, self.startup, self.users,
                      self.details, self.services, self.settings_tab]
        for p in self.pages:
            self.stack.addWidget(p)
        self.nav.idClicked.connect(self.show_page)

        # Coleta em segundo plano
        self.thread = QThread(self)
        self.worker = Worker(self.sampler)
        self.worker.interval = self.settings.speed
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.start)
        self.worker.snapshot.connect(self.on_snapshot)
        self.request_tick.connect(self.worker.tick)
        self.interval_changed.connect(self.worker.set_interval)
        self.thread.start()
        self.performance.set_span(60 * (self.settings.speed or 1))

        self._shortcuts()
        QTimer.singleShot(1500, self.check_diagnostics)
        self.updates = UPD.manager()
        self.updates.found.connect(self.on_update_found)
        self.updates.up_to_date.connect(self.settings_tab.on_up_to_date)
        self.updates.failed.connect(self.settings_tab.on_update_failed)
        if self.updates.pending() is not None:
            QTimer.singleShot(0, lambda: self.on_update_found(self.updates.pending(), auto=True))
        self.updates.start_auto()
        s = QSettings()
        geo = s.value("geometry")
        if geo is None or not self.restoreGeometry(geo):
            self._default_geometry()
        self._fit_to_screen()
        self.show_page(min(self.settings.start_page, len(PAGES) - 1))
        if self.settings.always_on_top:
            self.set_on_top(True)
        self.paused = self.settings.speed == 0
        self._update_pill()

    # ---------------------------------------------------------------- tamanho da janela
    DEFAULT_W, DEFAULT_H = 1440, 880      # lista inteira + painel de detalhes lado a lado

    def _screen_rect(self):
        scr = self.screen() or QApplication.primaryScreen()
        return scr.availableGeometry() if scr is not None else None

    def _default_geometry(self) -> None:
        """Primeira abertura: tamanho que mostra a lista e o painel lado a lado, cabendo na tela."""
        r = self._screen_rect()
        if r is None:
            self.resize(self.DEFAULT_W, self.DEFAULT_H)
            return
        w = min(self.DEFAULT_W, r.width() - 40)
        h = min(self.DEFAULT_H, r.height() - 40)
        if r.width() < self.DEFAULT_W or r.height() < 760:
            w, h = r.width(), r.height()      # tela pequena: usa a área toda
        self.resize(max(w, 640), max(h, 480))
        fr = self.frameGeometry()
        fr.moveCenter(r.center())
        self.move(fr.topLeft())

    def _fit_to_screen(self) -> None:
        """Nunca abre maior que a tela nem fora dela (ex.: geometria salva em outro monitor)."""
        r = self._screen_rect()
        if r is None or self.isMaximized():
            return
        w, h = min(self.width(), r.width()), min(self.height(), r.height())
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)
        x = min(max(self.x(), r.left()), r.right() - w + 1)
        y = min(max(self.y(), r.top()), r.bottom() - h + 1)
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    # ---------------------------------------------------------------- UI
    def _build_search(self) -> None:
        """Campo de busca único; fica no cabeçalho da página atual (quando ela tem lista)."""
        class SearchEdit(QLineEdit):
            def sizeHint(self):                  # noqa: N802 — pede a largura cheia; encolhe só se faltar espaço
                h = super().sizeHint()
                h.setWidth(self.maximumWidth())
                return h

        self.search = SearchEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Pesquisar nome, PID ou usuário")
        self.search.addAction(icons.icon("search", T.TEXT_DIM, 16), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(170)
        self.search.setMaximumWidth(250)
        self.search.setToolTip("Pesquisar (Ctrl+F) — um número procura o PID exato")
        self.search.textChanged.connect(self._search)

    def _nav_button(self, ic: str, label: str, tip: str) -> QPushButton:
        b = QPushButton("  " + label)
        b.setIcon(icons.icon(ic, T.TEXT, 18))
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip)
        return b

    def _sidebar(self) -> QWidget:
        """Barra lateral de altura total (Plasma 6 / Kirigami): app, navegação, resumo e ações."""
        self.sidebar = QFrame()
        self.sidebar.setObjectName("SideBar")
        self.sidebar.setFixedWidth(224)
        col = QVBoxLayout(self.sidebar)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        # Topo na cor do cabeçalho: continua a faixa do cabeçalho da página
        head = QFrame()
        head.setObjectName("SideHead")
        head.setFixedHeight(HEADER_H)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 0, 12, 0)
        hl.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icons.app_icon().pixmap(26, 26))
        hl.addWidget(logo)
        t = QLabel("TaskScope")
        t.setObjectName("AppName")
        hl.addWidget(t, 1)
        col.addWidget(head)

        body = QWidget()
        body.setObjectName("SideBody")
        self.nav_body = body
        bl = QVBoxLayout(body)
        bl.setContentsMargins(8, 8, 8, 8)
        bl.setSpacing(2)
        self.nav_highlight = anim.SlidingHighlight(body)
        self.nav = QButtonGroup(self)
        self.nav_buttons = []
        for i, (ic, label) in enumerate(PAGES):
            b = self._nav_button(ic, label, f"{label} (Ctrl+{i + 1})")
            b.setCheckable(True)
            self.nav.addButton(b, i)
            bl.addWidget(b)
            self.nav_buttons.append(b)
        bl.addStretch(1)
        cap = QLabel("Resumo")
        cap.setObjectName("SideCaption")
        bl.addWidget(cap)
        bl.addWidget(self._nav_stats())
        bl.addSpacing(6)
        self.admin_pill = btn("Administrador", "pill", tip="Privilégios de administrador ativos nesta sessão")
        self.admin_pill.setProperty("state", "warn")
        self.admin_pill.setIcon(icons.icon("shield", T.WARN, 14))
        self.admin_pill.hide()
        bl.addWidget(self.admin_pill, 0, Qt.AlignLeft)
        sep = QFrame()
        sep.setObjectName("SideSep")
        sep.setFixedHeight(1)
        bl.addWidget(sep)
        bl.addSpacing(4)
        self.diag_btn = self._nav_button("info", "Diagnóstico",
                                         "Verificar dependências, sensores e o que falta no sistema")
        self.diag_btn.setObjectName("DiagBtn")
        self.diag_btn.clicked.connect(self.open_diagnostics)
        bl.addWidget(self.diag_btn)
        self.settings_btn = self._nav_button("settings", "Configurações", f"Configurações (Ctrl+{len(PAGES) + 1})")
        self.settings_btn.setCheckable(True)
        self.nav.addButton(self.settings_btn, len(PAGES))
        bl.addWidget(self.settings_btn)
        self.nav_buttons.append(self.settings_btn)
        col.addWidget(body, 1)
        body.installEventFilter(self)
        self.paused = False
        return self.sidebar

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is getattr(self, "nav_body", None) and e.type() in (QEvent.Resize, QEvent.LayoutRequest, QEvent.Show):
            QTimer.singleShot(0, self.nav_highlight.sync)
        return super().eventFilter(obj, e)

    def _nav_stats(self) -> QWidget:
        """Resumo ao vivo (CPU, memória, disco, rede e GPU) no rodapé da barra lateral."""
        box = QFrame()
        box.setObjectName("NavStats")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(6, 6, 6, 8)
        lay.setSpacing(2)
        self.nav_rows = {}
        for key, name, dev in (("cpu", "CPU", "cpu"), ("mem", "Memória", "mem"), ("disk", "Disco", "disk"),
                               ("net", "Rede", "net"), ("gpu", "GPU", "gpu")):
            row = QWidget()
            row.setObjectName("NavStatRow")
            row.setAttribute(Qt.WA_StyledBackground, True)
            row.setCursor(Qt.PointingHandCursor)
            row.setToolTip(f"Abrir {name} em Desempenho")
            rl = QGridLayout(row)
            rl.setContentsMargins(6, 4, 6, 4)
            rl.setHorizontalSpacing(6)
            rl.setVerticalSpacing(3)
            nl = QLabel(name)
            nl.setObjectName("NavStatName")
            vl = QLabel("—")
            vl.setObjectName("NavStatValue")
            vl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bar = QProgressBar()
            bar.setObjectName("UsageBar")
            bar.setRange(0, 1000)
            bar.setTextVisible(False)
            rl.addWidget(nl, 0, 0)
            rl.addWidget(vl, 0, 1)
            rl.addWidget(bar, 1, 0, 1, 2)
            row.mousePressEvent = lambda _e, d=dev: self.open_device(d)
            row.setVisible(key != "gpu")
            lay.addWidget(row)
            self.nav_rows[key] = (row, bar, vl)
        self.nav_foot = QLabel("")
        self.nav_foot.setObjectName("NavStatFoot")
        self.nav_foot.setContentsMargins(6, 4, 6, 0)
        lay.addWidget(self.nav_foot)
        return box

    def _set_stat(self, key: str, pct: float, text: str) -> None:
        row, bar, vl = self.nav_rows[key]
        row.setVisible(True)
        anim.set_bar(bar, int(max(0.0, min(100.0, pct or 0)) * 10))
        level = "high" if (pct or 0) >= 90 else ""
        if bar.property("level") != level:
            bar.setProperty("level", level)
            bar.style().unpolish(bar)
            bar.style().polish(bar)
        if vl.text() != text:
            vl.setText(text)

    def open_device(self, kind: str) -> None:
        self.show_page(1)
        perf = self.performance
        for row, key in enumerate(perf.order):
            if key == kind or key.startswith(kind + ":"):
                perf.list.setCurrentRow(row)
                break

    # ---------------------------------------------------------------- diagnóstico
    def check_diagnostics(self) -> None:
        """Roda o diagnóstico e deixa o botão amarelo/vermelho quando falta algo importante."""
        from ..core.diagnostics import run_diagnostics
        try:
            rep = run_diagnostics(self.sampler, __version__)
        except Exception:                       # o diagnóstico nunca pode derrubar o app
            return None
        n, sev = rep.problems, rep.severity
        if n:
            self.diag_btn.setText(f"  Diagnóstico ({n})")
            self.diag_btn.setIcon(icons.icon("info", T.ERROR if sev == "error" else T.WARN, 18))
            falta = "\n".join(f"• {d.name} — {d.purpose}" for d in rep.missing if d.level != "Opcional")
            self.diag_btn.setToolTip(f"Falta no sistema:\n{falta}\n\nClique para ver como instalar.")
        else:
            self.diag_btn.setText("  Diagnóstico")
            self.diag_btn.setIcon(icons.icon("info", T.TEXT, 18))
            self.diag_btn.setToolTip("Tudo certo. Clique para ver os detalhes do sistema.")
        self.diag_btn.setProperty("state", sev)
        repolish(self.diag_btn)
        return rep

    def open_diagnostics(self) -> None:
        from .dialogs import DiagnosticsDialog
        while True:                       # código 2 = reabrir (depois de instalar / verificar de novo)
            rep = self.check_diagnostics()
            if rep is None or DiagnosticsDialog(rep, self).exec() != 2:
                break

    def _shortcuts(self):
        QShortcut(QKeySequence.Find, self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence("F5"), self, activated=self.request_refresh)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.open_run_task)
        QShortcut(QKeySequence("Escape"), self.search, activated=self.search.clear)
        QShortcut(QKeySequence("Delete"), self, activated=self._delete_key)
        for i in range(len(self.pages)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.show_page(i))

    def _delete_key(self):
        if self.stack.currentWidget() is self.processes:
            self.processes.end_selected()
        elif self.stack.currentWidget() is self.details:
            self.details._end()

    def show_page(self, i: int):
        page = self.pages[i]
        btn = self.nav.button(i)
        btn.setChecked(True)
        self.nav_highlight.move_to(btn, animate=self.stack.currentIndex() != i)
        searchable = page in (self.processes, self.details, self.users, self.services,
                              self.startup)

        def prepare():
            # Atualiza a página nova antes da transição (a animação já mostra os dados certos)
            self._sync_extras()
            head = getattr(page, "head", None)
            if searchable and head is not None:
                head.set_search(self.search)
            else:
                self.search.hide()
            if searchable and hasattr(page, "view"):
                page.view.set_filter(self.search.text())
            if page is self.startup:
                self.startup.refresh()
            elif page is self.services:
                self.services.refresh()
            if self.last is not None:
                self._update_page(self.last)
        self.stack.set_index(i, prepare)

    def _search(self, text: str):
        page = self.stack.currentWidget()
        if hasattr(page, "view"):
            page.view.set_filter(text)

    def _pause(self, on: bool):
        self.paused = on
        self.interval_changed.emit(0.0 if on else (self.settings.speed or 1.0))
        self._update_pill()

    def _update_pill(self):
        # Sem indicador "AO VIVO" no topo: só a faixa de aviso quando a atualização está pausada.
        if self.paused:
            self.pause_band.show_message("A atualização em tempo real está pausada. Os valores exibidos "
                                         "podem estar desatualizados.", "Retomar", lambda: self._pause(False))
        else:
            self.pause_band.dismiss()

    def set_speed(self, sec: float):
        self.settings.speed = sec
        self.settings.save()
        self.paused = sec == 0
        self.interval_changed.emit(sec)
        self._update_pill()
        self.performance.set_span(60 * (sec or 1))

    def set_on_top(self, on: bool):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()

    # ---------------------------------------------------------------- dados
    def request_refresh(self):
        QTimer.singleShot(150, self.request_tick.emit)

    def on_snapshot(self, snap):
        self.last = snap
        self.performance.update_snapshot(snap, visible=self.stack.currentWidget() is self.performance
                                         and not self.isMinimized())
        self._update_page(snap)
        used = snap.mem.total - snap.mem.available
        mem_pct = used / snap.mem.total * 100 if snap.mem.total else 0
        disk = max((d.active for d in snap.disks), default=0.0)
        ct = snap.cpu_temp
        self._set_stat("cpu", snap.cpu_total,
                       fmt_pct(snap.cpu_total, 0) + (f" · {ct:.0f} °C" if ct is not None else ""))
        self._set_stat("mem", mem_pct, fmt_pct(mem_pct, 0))
        self._set_stat("disk", disk, fmt_pct(disk, 0))
        net_max = max((n.speed_mbps for n in snap.nets if n.up and n.kind != "Virtual"), default=0) or 100
        self._set_stat("net", snap.net_total_rate * 8 / (net_max * 1e6) * 100, fmt_bits(snap.net_total_rate))
        if snap.gpus:
            # GPU mais ocupada (ou a primeira), com uso e temperatura
            g = max(snap.gpus, key=lambda x: (x.util or 0, x.temp or 0))
            text = fmt_pct(g.util, 0) if g.util is not None else "—"
            if g.temp is not None:
                text += f" · {g.temp:.0f} °C"
            self._set_stat("gpu", g.util or 0, text)
            self.nav_rows["gpu"][0].setToolTip(f"{g.name} — abrir em Desempenho")
        self.nav_foot.setText(f"{snap.n_procs} processos · {snap.n_threads} threads")
        self.admin_pill.setVisible(RootShell.active())

    def _sync_extras(self) -> None:
        """Rede/GPU por processo (ss + varredura de /proc/*/fd) só quando há uma lista de processos na tela."""
        page = self.stack.currentWidget()
        self.sampler.proc_extras = (not self.isMinimized() and self.isVisible() and
                                    page in (self.processes, self.details, self.users))

    def set_list_font(self, pt: float) -> None:
        from .dataview import TreeModel
        self.settings.list_pt = pt
        self.settings.save()
        TreeModel._BOLD = None
        T.install(QApplication.instance(), None, pt)
        for p in self.pages:
            if hasattr(p, "view"):
                p.view.model_.layoutChanged.emit()

    # ------------------------------------------------------------------ atualizações (GitHub)
    def on_update_found(self, rel, auto: bool | None = None) -> None:
        manual = self.updates.last_manual if auto is None else (not auto)
        self.settings_tab.on_update_found(rel)
        if manual:
            self.update_band.dismiss()
            UPD.show_update_dialog(self, rel, self.updates)
            return
        self.update_band.show_message(
            f"<b>TaskScope {rel.version}</b> está disponível no GitHub (você usa a {UPD.U.current_version()}).",
            "Ver novidades", lambda: (self.update_band.dismiss(), UPD.show_update_dialog(self, rel, self.updates)),
            "Pular versão", lambda: (UPD.UpdateManager.skip(rel.version), self.update_band.dismiss()))

    def set_theme(self, mode: str) -> None:
        """Troca o tema: aplica a paleta e recria a janela (as cores ficam embutidas em ícones e gráficos)."""
        if mode == self.settings.theme:
            return
        self.settings.theme = mode
        self.settings.save()
        from .dataview import TreeModel
        TreeModel._BOLD = None
        TreeModel._colors = {}
        T.install(QApplication.instance(), mode, self.settings.list_pt)
        geo = self.saveGeometry()
        maximized = self.isMaximized()
        page_i = self.stack.currentIndex()
        w = MainWindow()                    # abre a nova antes de fechar esta (o app não pode sair)
        w.restoreGeometry(geo)
        w.showMaximized() if maximized else w.show()
        w.show_page(page_i)
        w.processes.side_btn.setChecked(self.processes.side_btn.isChecked())   # mantém o painel como estava
        w.details.side_btn.setChecked(self.details.side_btn.isChecked())
        _WINDOWS[:] = [w]
        self.close()
        self.deleteLater()

    def changeEvent(self, e):
        super().changeEvent(e)
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.WindowStateChange:
            self._sync_extras()
            if not self.isMinimized():
                self.request_refresh()

    def _update_page(self, snap):
        # Com um menu aberto (clique direito, cabeçalho, combo) a lista não é reconstruída:
        # isso evitava que o menu travasse ou perdesse a linha selecionada.
        if QApplication.activePopupWidget() is not None or QApplication.mouseButtons() != Qt.NoButton:
            return
        if self.isMinimized():               # minimizado: nada para desenhar
            return
        page = self.stack.currentWidget()
        if page is self.processes:
            self.processes.update_snapshot(snap)
        elif page is self.details:
            self.details.update_snapshot(snap)
        elif page is self.users:
            self.users.update_snapshot(snap)
        elif page is self.services and time.monotonic() - self._svc_t > 10:
            self._svc_t = time.monotonic()
            self.services.refresh()

    # ---------------------------------------------------------------- navegação/diálogos
    def goto_details(self, pid: int):
        self.show_page(4)
        if self.last:
            self.details.update_snapshot(self.last)
        self.details.select_pid(pid)

    def goto_service(self, unit: str, user: bool):
        self.show_page(5)
        self.services.goto(unit, user)

    def open_properties(self, pid: int):
        ProcessProperties(pid, self).exec()

    def open_affinity(self, pids, name):
        AffinityDialog(pids, name, self).exec()

    def open_run_task(self):
        RunTaskDialog(self).exec()
        self.request_refresh()

    def closeEvent(self, e):
        s = QSettings()
        s.setValue("geometry", self.saveGeometry())
        for p in self.pages:
            if hasattr(p, "view"):
                p.view.save_columns()
        QMetaObject.invokeMethod(self.worker, "stop", Qt.BlockingQueuedConnection)
        self.thread.quit()
        self.thread.wait(2000)
        RootShell.close()
        super().closeEvent(e)
