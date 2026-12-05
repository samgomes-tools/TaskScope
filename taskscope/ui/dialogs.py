"""Diálogos: propriedades do processo, afinidade, executar nova tarefa, inicialização."""
from __future__ import annotations

import os
import time

import psutil
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget, QHeaderView, QFileDialog)

from ..core import actions as A
from ..core.util import fmt_bytes, fmt_duration
from .common import button, show_errors
from .kit import ScopeDialog
from . import icons
from . import theme as T


def _table(headers: list[str], rows: list[list]) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setAlternatingRowColors(True)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            t.setItem(r, c, QTableWidgetItem(str(v)))
    t.horizontalHeader().setStretchLastSection(True)
    t.resizeColumnsToContents()
    return t


class ProcessProperties(ScopeDialog):
    def __init__(self, pid: int, parent=None):
        try:
            name = psutil.Process(pid).name()
        except psutil.Error:
            name = "processo"
        super().__init__(f"Propriedades de {name}", f"PID {pid}", parent, 780)
        self.setWindowTitle(f"Propriedades — PID {pid}")
        self.resize(780, 600)
        lay = self.body
        try:
            p = psutil.Process(pid)
            with p.oneshot():
                self._build(p, lay)
        except psutil.NoSuchProcess:
            lay.addWidget(QLabel("O processo não existe mais."))
        self.add_button("Fechar", "cancel", self.accept)

    @staticmethod
    def _safe(fn, default="Acesso negado"):
        try:
            v = fn()
            return v
        except psutil.AccessDenied:
            return default
        except (psutil.Error, OSError):
            return "—"

    def _build(self, p: psutil.Process, lay: QVBoxLayout) -> None:
        s = self._safe
        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.icon("app", T.ACCENT, 40).pixmap(40, 40))
        head.addWidget(ic)
        t = QLabel(f"<b style='font-size:14pt;color:{T.TEXT}'>{s(p.name)}</b><br>"
                   f"<span style='color:{T.TEXT_DIM}'>{s(p.exe, '')}</span>")
        t.setTextInteractionFlags(Qt.TextSelectableByMouse)
        head.addWidget(t, 1)
        lay.addLayout(head)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # Geral
        g = QWidget()
        f = QFormLayout(g)
        f.setLabelAlignment(Qt.AlignRight)
        f.setContentsMargins(16, 14, 16, 14)
        f.setVerticalSpacing(7)
        unit, _u = A.systemd_unit_of(p.pid)
        ct = s(p.cpu_times, None)
        aff = s(p.cpu_affinity, [])
        try:
            io = p.ionice()
            ion = {0: "Nenhuma", 1: "Tempo real", 2: "Melhor esforço", 3: "Ociosa"}.get(int(io.ioclass), "?")
            ion += f" ({io.value})" if int(io.ioclass) in (1, 2) else ""
        except (psutil.Error, OSError, AttributeError):
            ion = "—"
        rows = [
            ("PID", p.pid), ("Processo pai", f"{s(p.ppid)} ({self._pname(s(p.ppid, 0))})"),
            ("Usuário", s(p.username)),
            ("Status", {"running": "Em execução", "sleeping": "Em espera", "idle": "Ocioso",
                        "stopped": "Suspenso", "zombie": "Zumbi", "disk-sleep": "Aguardando E/S"}
             .get(s(p.status), s(p.status))),
            ("Linha de comando", " ".join(s(p.cmdline, []) or []) or "—"),
            ("Pasta de trabalho", s(p.cwd)),
            ("Iniciado em", time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(s(p.create_time, 0)))),
            ("Tempo de CPU", fmt_duration(ct.user + ct.system) if ct and not isinstance(ct, str) else "—"),
            ("Prioridade", f"{A.priority_label(s(p.nice, 0))} (nice {s(p.nice)})"),
            ("Prioridade de E/S", ion),
            ("Afinidade", ", ".join(map(str, aff)) if isinstance(aff, list) else aff),
            ("Threads", s(p.num_threads)), ("Descritores abertos", s(p.num_fds)),
            ("Serviço systemd", unit or "—"),
            ("Terminal", s(p.terminal) or "—"),
        ]
        for k, v in rows:
            lab = QLabel(str(v))
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            f.addRow(QLabel(f"<span style='color:{T.TEXT_DIM}'>{k}</span>"), lab)
        tabs.addTab(g, "Geral")

        # Memória
        mw = QWidget()
        mf = QFormLayout(mw)
        mf.setContentsMargins(16, 14, 16, 14)
        mf.setVerticalSpacing(7)
        mi = s(p.memory_info, None)
        full = s(p.memory_full_info, None)
        if mi and not isinstance(mi, str):
            for k, v in (("Conjunto de trabalho (RSS)", mi.rss), ("Memória virtual", mi.vms),
                         ("Compartilhada", mi.shared), ("Código", mi.text), ("Dados + pilha", mi.data)):
                mf.addRow(QLabel(f"<span style='color:{T.TEXT_DIM}'>{k}</span>"), QLabel(fmt_bytes(v)))
        if full and not isinstance(full, str):
            for k, v in (("Privada (USS)", full.uss), ("Proporcional (PSS)", full.pss),
                         ("Em swap", full.swap)):
                mf.addRow(QLabel(f"<span style='color:{T.TEXT_DIM}'>{k}</span>"), QLabel(fmt_bytes(v)))
        tabs.addTab(mw, "Memória")

        # Threads (com o ponto de espera, como "Analisar cadeia de espera")
        trs = []
        try:
            for th in p.threads():
                base = f"/proc/{p.pid}/task/{th.id}"
                try:
                    with open(f"{base}/comm") as fh:
                        comm = fh.read().strip()
                    with open(f"{base}/stat") as fh:
                        state = fh.read().rsplit(")", 1)[1].split()[0]
                    with open(f"{base}/wchan") as fh:
                        wchan = fh.read().strip() or "—"
                except OSError:
                    comm, state, wchan = "?", "?", "—"
                trs.append([th.id, comm, {"R": "Executando", "S": "Aguardando", "D": "Aguardando E/S",
                                          "T": "Parado", "Z": "Zumbi", "I": "Ocioso"}.get(state, state),
                            wchan, f"{th.user_time + th.system_time:.2f} s"])
        except psutil.Error:
            pass
        tabs.addTab(_table(["TID", "Nome", "Estado", "Esperando em", "Tempo de CPU"], trs), "Threads")

        # Arquivos
        files = s(p.open_files, [])
        rows_f = [[f_.fd, f_.path, getattr(f_, "mode", "")] for f_ in files] if isinstance(files, list) else []
        tabs.addTab(_table(["FD", "Caminho", "Modo"], rows_f), "Arquivos abertos")

        # Conexões
        conns = s(lambda: p.net_connections(kind="inet"), [])
        rows_c = []
        if isinstance(conns, list):
            for c in conns:
                la = f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else ""
                ra = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else ""
                proto = "TCP" if c.type == 1 else "UDP"
                rows_c.append([proto, la, ra, c.status])
        tabs.addTab(_table(["Protocolo", "Endereço local", "Endereço remoto", "Estado"], rows_c), "Rede")

        # Ambiente
        env = s(p.environ, {})
        txt = QPlainTextEdit("\n".join(f"{k}={v}" for k, v in sorted(env.items()))
                             if isinstance(env, dict) else str(env))
        txt.setReadOnly(True)
        txt.setObjectName("Console")
        tabs.addTab(txt, "Ambiente")

    @staticmethod
    def _pname(pid) -> str:
        try:
            return psutil.Process(int(pid)).name()
        except (psutil.Error, ValueError, TypeError):
            return "não existe"


class AffinityDialog(ScopeDialog):
    def __init__(self, pids: list[int], name: str, parent=None):
        super().__init__("Afinidade do processador",
                         f"Em quais processadores \"{name}\" pode ser executado?", parent, 460)
        self.pids = pids
        lay = self.body
        n = psutil.cpu_count() or 1
        try:
            cur = set(psutil.Process(pids[0]).cpu_affinity())
        except (psutil.Error, IndexError):
            cur = set(range(n))
        self.all = QCheckBox("<Todos os processadores>")
        self.all.setChecked(len(cur) == n)
        lay.addWidget(self.all)
        grid = QGridLayout()
        self.boxes = []
        cols = 4 if n > 8 else 2
        for i in range(n):
            b = QCheckBox(f"CPU {i}")
            b.setChecked(i in cur)
            b.toggled.connect(self._sync)
            grid.addWidget(b, i // cols, i % cols)
            self.boxes.append(b)
        lay.addLayout(grid)
        self.all.toggled.connect(lambda on: [b.setChecked(on) for b in self.boxes])
        self.add_cancel()
        self.add_button("Aplicar", "blue", self._apply)

    def _sync(self):
        self.all.blockSignals(True)
        self.all.setChecked(all(b.isChecked() for b in self.boxes))
        self.all.blockSignals(False)

    def _apply(self):
        cpus = [i for i, b in enumerate(self.boxes) if b.isChecked()]
        if not cpus:
            show_errors(self, ["Selecione pelo menos um processador."])
            return
        errs = A.set_affinity(self.pids, cpus)
        show_errors(self, errs)
        self.accept()


class RunTaskDialog(ScopeDialog):
    def __init__(self, parent=None):
        super().__init__("Criar nova tarefa",
                         "Digite o nome de um programa ou comando e o TaskScope o executará.", parent, 560)
        lay = self.body
        row = QHBoxLayout()
        row.addWidget(QLabel("Abrir:"))
        self.cmd = QLineEdit()
        self.cmd.setPlaceholderText("ex.: firefox, konsole, /caminho/do/programa")
        row.addWidget(self.cmd, 1)
        browse = button("Procurar…")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        lay.addLayout(row)
        self.admin = QCheckBox("Criar esta tarefa com privilégios administrativos")
        lay.addWidget(self.admin)
        self.add_cancel()
        self.add_button("Executar", "green", self._run).setDefault(True)
        self.cmd.returnPressed.connect(self._run)

    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Procurar", "/usr/bin")
        if f:
            self.cmd.setText(f)

    def _run(self):
        try:
            A.run_new_task(self.cmd.text().strip(), self.admin.isChecked())
            self.accept()
        except (A.ActionError, OSError, ValueError) as e:
            show_errors(self, [str(e)])


class AddStartupDialog(ScopeDialog):
    def __init__(self, parent=None):
        super().__init__("Adicionar à inicialização",
                         "O programa será iniciado automaticamente quando você entrar na sessão.", parent, 520)
        lay = self.body
        f = QFormLayout()
        f.setVerticalSpacing(10)
        self.name = QLineEdit()
        self.cmd = QLineEdit()
        self.comment = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(self.cmd, 1)
        b = button("Procurar…")
        b.clicked.connect(self._browse)
        row.addWidget(b)
        f.addRow("Nome:", self.name)
        f.addRow("Comando:", row)
        f.addRow("Descrição:", self.comment)
        lay.addLayout(f)
        self.add_cancel()
        self.add_button("Adicionar", "green", self._ok)

    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Programa", "/usr/bin")
        if f:
            self.cmd.setText(f)
            if not self.name.text():
                self.name.setText(os.path.basename(f))

    def _ok(self):
        if not self.name.text().strip() or not self.cmd.text().strip():
            show_errors(self, ["Preencha o nome e o comando."])
            return
        self.accept()


class TextDialog(ScopeDialog):
    def __init__(self, title: str, text: str, parent=None, subtitle: str = ""):
        super().__init__(title, subtitle, parent, 780)
        self.resize(780, 520)
        t = QPlainTextEdit(text)
        t.setReadOnly(True)
        t.setObjectName("Console")
        self.body.addWidget(t, 1)
        self.add_button("Fechar", "cancel", self.accept)


class DiagnosticsDialog(ScopeDialog):
    """O que o TaskScope encontrou no sistema, o que falta e o comando para instalar."""

    def __init__(self, report, parent=None):
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFrame, QGridLayout, QHeaderView,
                                       QScrollArea)
        from ..core.diagnostics import ESSENCIAL, OPCIONAL
        n = report.problems
        sub = ("Tudo certo: nenhuma dependência importante faltando." if not n else
               f"{n} {'item importante faltando' if n == 1 else 'itens importantes faltando'} — "
               "veja abaixo como instalar.")
        super().__init__("Diagnóstico", sub, parent, 900)
        self.resize(940, 720)
        self.report = report
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(8)
        from PySide6.QtWidgets import QLayout
        lay.setSizeConstraint(QLayout.SetMinimumSize)     # itens não são espremidos na rolagem
        self.area = area

        def section(text):
            s = QLabel(text)
            s.setObjectName("SectionLabel")
            lay.addSpacing(4)
            lay.addWidget(s)

        def table(headers, rows, colors, stretch_col):
            t = QTableWidget(len(rows), len(headers))
            t.setHorizontalHeaderLabels(list(headers))
            t.verticalHeader().hide()
            t.setAlternatingRowColors(True)
            t.setEditTriggers(QAbstractItemView.NoEditTriggers)
            t.setSelectionMode(QAbstractItemView.NoSelection)
            t.setFocusPolicy(Qt.NoFocus)
            t.setShowGrid(False)
            for r_, row in enumerate(rows):
                for c, v in enumerate(row):
                    it = QTableWidgetItem(str(v))
                    it.setToolTip(str(v))
                    if c == 0:
                        it.setTextAlignment(Qt.AlignCenter)
                        it.setForeground(QColor(colors[r_]))
                    t.setItem(r_, c, it)
            h = t.horizontalHeader()
            h.setSectionResizeMode(QHeaderView.ResizeToContents)
            h.setSectionResizeMode(0, QHeaderView.Fixed)
            h.setSectionResizeMode(stretch_col, QHeaderView.Stretch)   # descrição ocupa o resto
            t.setColumnWidth(0, 34)
            t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            t.setTextElideMode(Qt.ElideRight)
            hgt = t.horizontalHeader().height() + sum(t.rowHeight(i) for i in range(len(rows))) + 4
            t.setFixedHeight(min(hgt, 520))
            t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            return t

        # Sistema
        section("Sistema")
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(3)
        for i, (k, v) in enumerate(report.system):
            kl = QLabel(k)
            kl.setProperty("kind", "dim")
            vl = QLabel(v)
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(kl, i // 2, (i % 2) * 2)
            grid.addWidget(vl, i // 2, (i % 2) * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        lay.addLayout(grid)

        # Dependências
        section("Dependências")
        rows, colors = [], []
        for d in report.deps:
            rows.append(["✔" if d.ok else "✖", d.name, d.level, d.package if not d.ok else "—",
                         d.purpose + (f" — {d.note}" if d.note else "")])
            colors.append(T.GREEN if d.ok else T.ERROR if d.level == ESSENCIAL else
                          T.TEXT_DIM if d.level == OPCIONAL else T.WARN)
        lay.addWidget(table(["", "Programa", "Nível", "Pacote", "Para que serve"], rows, colors, 4))

        # Hardware
        section("Sensores e hardware")
        rows = [["✔" if ok else "—", k, v] for k, ok, v in report.hardware]
        colors = [T.GREEN if ok else T.WARN for _k, ok, _v in report.hardware]
        lay.addWidget(table(["", "Item", "Situação"], rows, colors, 2))

        # Instalação
        section("Instalar o que falta")
        cmd = report.install_command()
        distro = QLabel(f"Distribuição detectada: <b style='color:{T.TEXT}'>{report.distro_name}</b> "
                        f"· gerenciador de pacotes: <b style='color:{T.TEXT}'>{report.manager}</b>")
        lay.addWidget(distro)
        self.proc = None
        if cmd:
            row = QHBoxLayout()
            self.cmd = QLineEdit(cmd)
            self.cmd.setReadOnly(True)
            self.cmd.setObjectName("CommandLine")
            row.addWidget(self.cmd, 1)
            copy_b = button("Copiar comando", "", "", "Copia o comando para colar no terminal")
            copy_b.clicked.connect(lambda: (QApplication.clipboard().setText(cmd), self._toast("Comando copiado.")))
            row.addWidget(copy_b)
            self.install_b = button("Instalar agora", "green", "",
                                    "Instala os pacotes que faltam (pede a senha de administrador)")
            self.install_b.clicked.connect(self._install)
            row.addWidget(self.install_b)
            lay.addLayout(row)
            # A saída da instalação fica FORA da rolagem (logo acima do rodapé), sempre visível
            self.console = QPlainTextEdit()
            self.console.setObjectName("Console")
            self.console.setReadOnly(True)
            self.console.setFixedHeight(190)
            self.console.hide()
            self.recheck_b = button("Verificar novamente", "blue", "", "Roda o diagnóstico outra vez")
            self.recheck_b.clicked.connect(lambda: self.done(2))
            self.recheck_b.hide()
        else:
            ok = QLabel("✓  Nada faltando.")
            ok.setStyleSheet(f"color: {T.GREEN}; font-weight: 600;")
            lay.addWidget(ok)
        lay.addStretch(1)
        area.setWidget(inner)
        self.body.addWidget(area, 1)
        if cmd:
            self.body.addWidget(self.console)
            self.body.addWidget(self.recheck_b, 0, Qt.AlignLeft)
        self.toast = QLabel("")
        self.toast.setProperty("kind", "dim")
        self.footer.insertWidget(0, self.toast)
        self.add_button("Fechar", "cancel", self.accept)
        self.add_button("Copiar tudo", "green", self._copy_all)

    def _toast(self, text):
        self.toast.setText(text)

    # ---------------------------------------------------------------- instalação
    def _install(self):
        from PySide6.QtCore import QProcess, QProcessEnvironment
        from ..core import diagnostics as D
        from ..core.util import spawn, sys_env
        from .kit import ask, message
        rep = self.report
        pk = ", ".join(rep.packages)
        if not ask(self, "Instalar dependências",
                   f"Instalar {pk} com o {rep.manager}?\n\nSerá pedida a senha de administrador. "
                   f"A instalação usa o gerenciador de pacotes da sua distribuição ({rep.distro_name}).",
                   "Instalar"):
            return
        script = rep.install_script()
        if not rep.gui_auth_available():
            # Sem pkexec/agente polkit não há janela de senha: abre um terminal com sudo
            argv = D.terminal_argv(script)
            if argv is None:
                message(self, "Não encontrei um terminal para abrir. Copie o comando e rode no terminal:\n\n"
                        + rep.install_command(), "Instalar dependências", "warn")
                return
            spawn(argv)
            self._show_console()
            self.console.setPlainText("Abri um terminal com o comando de instalação (sudo).\n"
                                      "Digite sua senha lá e, quando terminar, clique em "
                                      "\"Verificar novamente\".")
            self.recheck_b.show()
            return
        self._show_console()
        self.console.setPlainText(f"$ pkexec sh -c '{script}'\n")
        self.install_b.setEnabled(False)
        self.install_b.setText("INSTALANDO…")
        p = QProcess(self)
        env = QProcessEnvironment()
        for k, v in sys_env().items():
            env.insert(k, v)
        p.setProcessEnvironment(env)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.readyReadStandardOutput.connect(
            lambda: (self.console.appendPlainText(bytes(p.readAllStandardOutput()).decode(errors="replace")
                                                  .rstrip()),
                     self.console.verticalScrollBar().setValue(self.console.verticalScrollBar().maximum())))
        p.finished.connect(self._install_done)
        self.proc = p
        p.start("pkexec", ["sh", "-c", script])

    def _show_console(self):
        self.console.show()

    def _install_done(self, code, _status=None):
        self.install_b.setText("Instalar agora")
        self.install_b.setEnabled(True)
        if code == 0:
            self.console.appendPlainText("\n✓ Instalação concluída.")
            self._toast("Instalado. Verificando de novo…")
            from PySide6.QtCore import QTimer
            QTimer.singleShot(900, lambda: self.done(2))      # reabre com o diagnóstico atualizado
        elif code in (126, 127):
            self.console.appendPlainText("\nAutenticação cancelada ou negada (ou o polkit não está disponível). "
                                         "Nada foi instalado. Se a janela de senha não apareceu, use "
                                         "\"Copiar comando\" e rode no terminal.")
        else:
            self.console.appendPlainText(f"\n✕ A instalação falhou (código {code}). Veja as mensagens acima.")
            if self.report.distro == "arch":
                self.console.appendPlainText("Dica: se o pacman não achar o pacote, atualize o sistema "
                                             "(sudo pacman -Syu) e tente de novo.")
        self.recheck_b.show()

    def reject(self):
        if self.proc is not None and self.proc.state() != 0:
            return                                   # não fecha no meio da instalação
        super().reject()

    def _copy_all(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.report.as_text())
        self._toast("Diagnóstico copiado — cole na conversa se precisar de ajuda.")
