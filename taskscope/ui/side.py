"""Painel lateral de detalhes do processo selecionado."""
from __future__ import annotations

import os
import time

import psutil
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QLabel, QLayout, QMenu, QProgressBar, QScrollArea,
                               QVBoxLayout, QHBoxLayout, QWidget)

from ..core import actions as A
from ..core.util import fmt_bits, fmt_bytes, fmt_duration, fmt_pct, fmt_rate, open_path
from . import icons
from .common import confirm, show_errors
from .kit import btn
from . import anim
from . import theme as T

STATUS = {"running": "Em execução", "sleeping": "Em espera", "idle": "Ocioso", "stopped": "Suspenso",
          "zombie": "Zumbi", "disk-sleep": "Aguardando E/S", "tracing-stop": "Depurando"}

KEYS = ["Status", "PID", "Usuário", "CPU", "Memória", "Disco", "Rede", "GPU", "Threads",
        "Prioridade", "Tempo de CPU", "Iniciado", "Caminho", "Linha de comando"]


class ProcessSide(QFrame):
    def __init__(self, win, show_details_button: bool = True, parent=None):
        super().__init__(parent)
        self.win = win
        self.setObjectName("Side")
        self.setMinimumWidth(310)
        self.setMaximumWidth(430)
        self.setFixedWidth(330)
        self.pids: list[int] = []
        self.primary = 0
        self.label = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 14)
        outer.setSpacing(12)

        # Cabeçalho: ícone + título + subtítulo
        head = QHBoxLayout()
        head.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(54, 54)
        head.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel("Nenhum processo")
        self.title.setObjectName("SideTitle")
        self.title.setWordWrap(True)
        self.sub = QLabel("Selecione um item na lista")
        self.sub.setObjectName("SideSub")
        self.sub.setWordWrap(True)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        col.addStretch(1)
        head.addLayout(col, 1)
        outer.addLayout(head)

        # Botão principal
        self.end_btn = btn("✕  Finalizar tarefa", "danger", self._end)
        self.end_btn.setMinimumHeight(36)
        outer.addWidget(self.end_btn)

        # Ações em grade de 2 colunas de mesma largura
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.eff_btn = btn("◐  Eficiência", "side", self._eff, "Modo de eficiência")
        self.susp_btn = btn("⏸  Suspender", "side", self._suspend)
        self.prio_btn = btn("⇅  Prioridade", "side", self._prio_menu)
        self.aff_btn = btn("▦  Afinidade", "side", lambda: win.open_affinity(self.pids, self.label))
        self.loc_btn = btn("▤  Abrir local", "side", self._open_location)
        self.prop_btn = btn("ⓘ  Propriedades", "side", lambda: win.open_properties(self.primary))
        self.tree_btn = btn("✕  Finalizar árvore", "side", self._end_tree)
        self.det_btn = btn("☰  Ir p/ detalhes", "side", lambda: win.goto_details(self.primary))
        buttons = [self.eff_btn, self.susp_btn, self.prio_btn, self.aff_btn, self.loc_btn,
                   self.prop_btn, self.tree_btn]
        if show_details_button:
            buttons.append(self.det_btn)
        for i, b in enumerate(buttons):
            grid.addWidget(b, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        outer.addLayout(grid)

        # Seção USO: barras de CPU e memória do item selecionado
        sec_u = QLabel("Uso")
        sec_u.setObjectName("SectionLabel")
        outer.addWidget(sec_u)
        ug = QGridLayout()
        ug.setHorizontalSpacing(10)
        ug.setVerticalSpacing(4)
        self.bars = {}
        for r, name in enumerate(("CPU", "Memória")):
            nl = QLabel(name)
            nl.setObjectName("UsageName")
            vl = QLabel("—")
            vl.setObjectName("UsageValue")
            vl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bar = QProgressBar()
            bar.setObjectName("UsageBar")
            bar.setRange(0, 1000)
            bar.setTextVisible(False)
            ug.addWidget(nl, r * 2, 0)
            ug.addWidget(vl, r * 2, 1)
            ug.addWidget(bar, r * 2 + 1, 0, 1, 2)
            self.bars[name] = (bar, vl)
        outer.addLayout(ug)

        # Seção DETALHES
        sec = QLabel("Detalhes")
        sec.setObjectName("SectionLabel")
        outer.addWidget(sec)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        self.kv = QGridLayout(inner)
        self.kv.setSizeConstraint(QLayout.SetMinimumSize)
        self.kv.setContentsMargins(0, 0, 4, 0)
        self.kv.setHorizontalSpacing(12)
        self.kv.setVerticalSpacing(5)
        self.vals: dict[str, QLabel] = {}
        for r, k in enumerate(KEYS):
            kl = QLabel(k)
            kl.setObjectName("Key")
            vl = QLabel("—")
            vl.setObjectName("Val")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.kv.addWidget(kl, r, 0, Qt.AlignTop)
            self.kv.addWidget(vl, r, 1)
            self.vals[k] = vl
        self.kv.setColumnStretch(1, 1)
        self.kv.setRowStretch(len(KEYS), 1)
        area.setWidget(inner)
        outer.addWidget(area, 1)
        self.set_target([], 0, "", None)

    # ---------------------------------------------------------------- dados
    def set_target(self, pids: list[int], primary: int, label: str, icon) -> None:
        self.pids, self.primary, self.label = list(pids), primary, label
        has = bool(pids)
        for b in (self.end_btn, self.eff_btn, self.susp_btn, self.prio_btn, self.aff_btn,
                  self.loc_btn, self.prop_btn, self.tree_btn, self.det_btn):
            b.setEnabled(has)
        if icon is None:
            if len(self.pids) > 1:
                icon = icons.icon("processes", T.ACCENT, 54)
            else:
                icon = icons.process_icon(label, size=54) if label else icons.icon("processes", T.TEXT_FAINT, 54)
        self.icon.setPixmap(icon.pixmap(54, 54))
        if not has:
            for bar, vl in self.bars.values():
                bar.setValue(0)
                vl.setText("—")
            self.title.setText("Nenhum processo")
            self.sub.setText("Selecione um item na lista para ver os detalhes e as ações.")
            for v in self.vals.values():
                v.setText("—")
            return
        self.title.setText(label)
        self.det_btn.setEnabled(len(pids) == 1 or primary in pids)

    def update_snapshot(self, snap) -> None:
        if not self.pids:
            return
        procs = [snap.procs[p] for p in self.pids if p in snap.procs]
        if not procs:
            self.sub.setText("O processo foi encerrado.")
            for b in (self.end_btn, self.eff_btn, self.susp_btn, self.prio_btn, self.aff_btn,
                      self.loc_btn, self.prop_btn, self.tree_btn, self.det_btn):
                b.setEnabled(False)
            return
        main = snap.procs.get(self.primary, procs[0])
        n = len(procs)
        self.sub.setText(f"PID {main.pid} · {main.user}" + (f" · {n} processos" if n > 1 else ""))
        stopped = all(p.status == "stopped" for p in procs)
        self.susp_btn.setText("▶  Retomar" if stopped else "⏸  Suspender")
        eff = all(p.nice >= 19 for p in procs)
        self.eff_btn.setText("◐  Eficiência ✓" if eff else "◐  Eficiência")
        v = self.vals
        v["Status"].setText(STATUS.get(main.status, main.status) + (" · Eficiência" if eff else ""))
        v["PID"].setText(str(main.pid) if n == 1 else f"{main.pid} (+{n - 1})")
        v["Usuário"].setText(main.user)
        cpu = sum(p.cpu for p in procs)
        mem = sum(p.mem for p in procs)
        mem_pct = mem / snap.mem.total * 100 if snap.mem.total else 0
        for name, pct, text in (("CPU", cpu, fmt_pct(cpu)),
                                ("Memória", mem_pct, f"{fmt_bytes(mem)} ({fmt_pct(mem_pct)})")):
            bar, vl = self.bars[name]
            anim.set_bar(bar, int(min(100.0, pct) * 10))
            level = "high" if pct >= 90 else ""
            if bar.property("level") != level:
                bar.setProperty("level", level)
                bar.style().unpolish(bar)
                bar.style().polish(bar)
            vl.setText(text)
        v["CPU"].setText(fmt_pct(cpu))
        v["Memória"].setText(fmt_bytes(sum(p.mem for p in procs)))
        v["Disco"].setText(fmt_rate(sum(p.disk_rate or 0 for p in procs)))
        v["Rede"].setText(fmt_bits(sum(p.net_rate for p in procs)))
        v["GPU"].setText(fmt_pct(min(100, sum(p.gpu for p in procs))))
        v["Threads"].setText(str(sum(p.threads for p in procs)))
        v["Prioridade"].setText(f"{A.priority_label(main.nice)} (nice {main.nice})")
        v["Tempo de CPU"].setText(fmt_duration(sum(p.cpu_time for p in procs)))
        v["Iniciado"].setText(time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(main.create_time)))
        v["Caminho"].setText(main.exe or "—")
        cmd = " ".join(main.cmdline) or f"[{main.name}]"
        v["Linha de comando"].setText(cmd if len(cmd) < 400 else cmd[:400] + "…")
        self.loc_btn.setEnabled(bool(main.exe))

    # ---------------------------------------------------------------- ações
    def _alive(self) -> list[int]:
        return [p for p in self.pids if psutil.pid_exists(p)]

    def _end(self):
        pids = self._alive()
        if not pids:
            return
        if self.win.settings.confirm_end and not confirm(
                self, "Finalizar tarefa", f"Finalizar \"{self.label}\"?", "Finalizar", True,
                "Dados não salvos nesse programa serão perdidos."):
            return
        show_errors(self, A.end_task(pids))
        self.win.request_refresh()

    def _end_tree(self):
        pids = self._alive()
        if not pids or not confirm(
                self, "Finalizar árvore de processos",
                f"Finalizar \"{self.label}\" e todos os processos filhos?", "Finalizar", True,
                "Dados não salvos nesses programas serão perdidos.",
                "Entendo que todos os processos filhos também serão fechados"):
            return
        show_errors(self, sum((A.end_tree(p) for p in pids), []))
        self.win.request_refresh()

    def _eff(self):
        pids = self._alive()
        if pids:
            show_errors(self, A.efficiency(pids, not A.is_efficiency(pids[0])))
            self.win.request_refresh()

    def _suspend(self):
        pids = self._alive()
        if not pids:
            return
        try:
            stopped = psutil.Process(pids[0]).status() == psutil.STATUS_STOPPED
        except psutil.Error:
            return
        show_errors(self, A.resume(pids) if stopped else A.suspend(pids))
        self.win.request_refresh()

    def _prio_menu(self):
        pids = self._alive()
        if not pids:
            return
        try:
            cur = A.priority_label(psutil.Process(pids[0]).nice())
        except psutil.Error:
            cur = ""
        m = QMenu(self)
        for label, value in A.PRIORITIES:
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(label == cur and value is not None)
            if value is None:
                a.triggered.connect(lambda: (show_errors(self, A.set_realtime(pids)), self.win.request_refresh()))
            else:
                a.triggered.connect(lambda _=False, v=value: (show_errors(self, A.set_nice(pids, v)),
                                                              self.win.request_refresh()))
        m.exec(self.prio_btn.mapToGlobal(self.prio_btn.rect().bottomLeft()))

    def _open_location(self):
        try:
            exe = psutil.Process(self.primary).exe()
        except psutil.Error:
            exe = ""
        if exe:
            open_path(os.path.dirname(exe))


SIDE_W = 330
SIDE_MIN_ROOM = 1000   # largura mínima da aba para mostrar o painel sem espremer a lista


def fit_side(tab) -> None:
    """Mostra o painel se o usuário quer e se há espaço; senão esconde até a janela crescer."""
    from . import anim
    wanted = tab.side_btn.isChecked()
    view = getattr(tab, "view", None)
    need = SIDE_MIN_ROOM
    if view is not None and hasattr(view, "required_width"):
        need = max(need, view.required_width() + SIDE_W)    # a lista inteira cabe ao lado do painel
    room = tab.width() >= need
    anim.slide_width(tab.side, wanted and room, SIDE_W)
    tab.side_btn.setToolTip("" if room or not wanted else
                            "Painel oculto: aumente a janela para exibi-lo")
