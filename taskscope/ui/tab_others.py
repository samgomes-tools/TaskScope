"""Abas Histórico de aplicativos, Inicialização, Usuários, Detalhes e Serviços."""
from __future__ import annotations

import os
import time
from collections import defaultdict

import psutil
from PySide6.QtCore import QSettings, QThread, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget)

from ..core import actions as A
from ..core import services as S
from ..core import startup as ST
from ..core import users as U
from ..core.collector import MY_UID
from ..core.util import fmt_bits, fmt_bytes, fmt_duration, fmt_pct, fmt_rate, open_path
from . import icons
from .common import button, confirm, info, page, process_menu, show_errors
from .side import ProcessSide, fit_side
from .dataview import Column, DataView, Node
from .dialogs import AddStartupDialog, TextDialog
from .tab_processes import proc_icon, proc_status
from . import theme as T


# ============================================================ Inicialização
class StartupTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.head, lay = page(self, "Inicialização",
                              "Programas iniciados automaticamente ao entrar na sessão (XDG autostart)")
        self.add_btn = self.head.add(button("＋  Adicionar", "tool"))
        self.add_btn.clicked.connect(self._add)
        self.head.add_sep()
        self.toggle_btn = self.head.add(button("⏻  Desabilitar", "tool"))
        self.toggle_btn.clicked.connect(self._toggle)
        self.rm_btn = self.head.add(button("✕  Remover", "tool"))
        self.rm_btn.clicked.connect(self._remove)
        self.cols = [
            Column("name", "Nome", 260, optional=False),
            Column("comment", "Descrição", 260),
            Column("status", "Status", 110),
            Column("running", "Em execução", 120),
            Column("mem", "Memória agora", 135, "right", fmt_bytes),
            Column("scope", "Origem", 90),
            Column("exec", "Comando", 280),
            Column("path", "Arquivo", 300, visible=False),
        ]
        self.view = DataView(self.cols, "startup", tree=False, stretch=True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.selectionModel().selectionChanged.connect(self._buttons)
        self.view.doubleClicked.connect(lambda *_: self._toggle())
        lay.addWidget(self.view, 1)
        self.info = QLabel("")
        self.info.setObjectName("PageFooter")
        lay.addWidget(self.info)
        self._buttons()

    def refresh(self):
        items = ST.list_items()
        snap = self.win.last
        running = defaultdict(int)
        if snap:
            for p in snap.procs.values():
                if p.uid == MY_UID:
                    running[p.name] += p.mem
                    eb = os.path.basename(p.exe) if p.exe else ""
                    if eb and eb != p.name:
                        running[eb] += p.mem
        nodes = []
        for it in items:
            b = it.binary
            is_running = b in running or b[:15] in running
            status = ("Habilitado" if it.enabled else "Desabilitado") + ("" if it.applies else " (outro ambiente)")
            nodes.append(Node(key=f"s:{it.file}", name=it.name, kind="item", data=it,
                              icon=icons.app_icon_for(it.icon),
                              color="" if it.enabled and it.applies else T.TEXT_FAINT,
                              values={"comment": it.comment, "status": status,
                                      "running": "Sim" if is_running else "Não",
                                      "mem": running.get(b) or running.get(b[:15]) if is_running else None,
                                      "scope": it.scope, "exec": it.exec, "path": it.path}))
        self.view.set_nodes(nodes)
        en = sum(1 for i in items if i.enabled and i.applies)
        self.info.setText(f"{len(items)} itens · {en} habilitados neste ambiente")
        self._buttons()

    def _sel(self):
        n = self.view.selected_nodes()
        return n[0].data if n else None

    def _buttons(self, *_):
        it = self._sel()
        self.toggle_btn.setEnabled(it is not None)
        self.rm_btn.setEnabled(it is not None)
        if it:
            self.toggle_btn.setText("⏻  Desabilitar" if it.enabled else "✓  Habilitar")

    def _toggle(self):
        it = self._sel()
        if not it:
            return
        try:
            ST.set_enabled(it, not it.enabled)
        except OSError as e:
            show_errors(self, [str(e)])
        self.refresh()

    def _add(self):
        d = AddStartupDialog(self)
        if d.exec():
            try:
                ST.add_item(d.name.text().strip(), d.cmd.text().strip(), d.comment.text().strip())
            except OSError as e:
                show_errors(self, [str(e)])
            self.refresh()

    def _remove(self):
        it = self._sel()
        if not it:
            return
        if it.system_path:
            if confirm(self, "Inicialização", f"\"{it.name}\" vem do sistema e não pode ser apagado. "
                       "Deseja desabilitá-lo para o seu usuário?", "Desabilitar"):
                ST.set_enabled(it, False)
        elif confirm(self, "Inicialização", f"Remover \"{it.name}\" da inicialização?", "Remover", True):
            ST.remove_item(it)
        self.refresh()

    def _menu(self, pos):
        n = self.view.node_at(pos)
        if not n:
            return
        it = n.data
        m = QMenu(self)
        m.addAction("Desabilitar" if it.enabled else "Habilitar").triggered.connect(self._toggle)
        m.addAction(icons.icon("folder", T.TEXT, 16), "Abrir local do arquivo").triggered.connect(
            lambda: open_path(os.path.dirname(it.path)))
        m.addAction(icons.icon("search", T.TEXT, 16), "Pesquisar online").triggered.connect(
            lambda: open_path("https://duckduckgo.com/?q=" + it.name.replace(" ", "+") + "+linux"))
        m.addAction(icons.icon("info", T.TEXT, 16), "Propriedades").triggered.connect(
            lambda: TextDialog(f"Propriedades — {it.name}", open(it.path, errors="replace").read(),
                               self).exec())
        m.addSeparator()
        m.addAction("Remover").triggered.connect(self._remove)
        m.exec(self.view.viewport().mapToGlobal(pos))


# ============================================================ Usuários
class UsersTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.head, lay = page(self, "Usuários")
        self.disc = self.head.add(button("◔  Desconectar", "tool"))
        self.disc.setToolTip("Bloqueia a tela da sessão selecionada")
        self.disc.clicked.connect(self._lock)
        self.logoff = self.head.add(button("⎋  Encerrar sessão", "tool"))
        self.logoff.clicked.connect(self._logoff)
        self.cols = [
            Column("name", "Usuário", 280, optional=False),
            Column("status", "Status", 110),
            Column("session", "Sessão", 140),
            Column("cpu", "CPU", 80, "right", fmt_pct, heat=60),
            Column("mem", "Memória", 100, "right", fmt_bytes, heat=4 * 1024 ** 3),
            Column("disk", "Disco", 90, "right", fmt_rate, heat=50 * 1024 ** 2),
            Column("net", "Rede", 95, "right", fmt_bits, heat=5 * 1024 ** 2),
            Column("gpu", "GPU", 70, "right", fmt_pct, heat=60),
            Column("procs", "Processos", 80, "right"),
        ]
        self.view = DataView(self.cols, "users", tree=True, stretch=True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.view, 1)
        self.sessions = []
        self._sess_t = 0.0

    def update_snapshot(self, snap):
        if time.monotonic() - self._sess_t > 5:
            self._sess_t = time.monotonic()
            # loginctl em segundo plano: não segura a interface
            if not getattr(self, "_sess_busy", False):
                self._sess_busy = True
                import threading

                def load():
                    try:
                        self.sessions = U.list_sessions()
                    finally:
                        self._sess_busy = False
                threading.Thread(target=load, daemon=True).start()
        by_user = defaultdict(list)
        for p in snap.procs.values():
            if not p.kernel:
                by_user[p.user].append(p)
        sess_by_user = defaultdict(list)
        for s in self.sessions:
            sess_by_user[s.user].append(s)
        nodes = []
        # Usuários com sessão primeiro, depois contas de sistema
        for user, ps in by_user.items():
            ss = sess_by_user.get(user, [])
            human = bool(ss) or (ps and (ps[0].uid == MY_UID or 1000 <= ps[0].uid < 60000))
            if not human and not self.win.settings.show_system_users:
                continue
            v = {"cpu": sum(p.cpu for p in ps), "mem": sum(p.mem for p in ps),
                 "disk": sum(p.disk_rate or 0 for p in ps), "net": sum(p.net_rate for p in ps),
                 "gpu": min(100, sum(p.gpu for p in ps)), "procs": len(ps),
                 "status": ("Ativo" if any(s.state == "active" for s in ss) else
                            "Conectado" if ss else "—"),
                 "session": ", ".join(f"{s.id} ({s.kind or s.tty or '?'})" for s in ss) or "—"}
            children = []
            for p in sorted(ps, key=lambda p: -p.mem):
                children.append(Node(key=f"u:{user}:{p.pid}", name=p.name, kind="proc", pids=[p.pid],
                                     icon=proc_icon(p),
                                     values={"cpu": p.cpu, "mem": p.mem, "disk": p.disk_rate,
                                             "net": p.net_rate, "gpu": p.gpu, "status": proc_status(p)},
                                     search=f"{p.name} {p.pid}"))
            nodes.append(Node(key=f"u:{user}", name=f"{user} ({len(ps)})", kind="app", values=v,
                              icon=icons.icon("users", T.ACCENT if ss else T.TEXT_DIM, 18),
                              children=children, data=ss, bold=bool(ss), search=user,
                              pids=[p.pid for p in ps]))
        self.view.set_nodes(nodes)
        self.head.sub.setText(f"{len(self.sessions)} sessões · usuário atual: {U.me()}")
        self.head.sub.show()

    def _sel_sessions(self):
        for n in self.view.selected_nodes():
            if n.kind == "app" and n.data:
                return n
        return None

    def _lock(self):
        n = self._sel_sessions()
        if not n:
            info(self, "Selecione um usuário com sessão aberta.")
            return
        for s in n.data:
            rc, out = U.lock_session(s.id)
            if rc != 0:
                show_errors(self, [out])

    def _logoff(self):
        n = self._sel_sessions()
        if not n:
            info(self, "Selecione um usuário com sessão aberta.")
            return
        user = n.data[0].user
        warn = " Esta é a SUA sessão: todos os seus programas serão fechados." if user == U.me() else ""
        if not confirm(self, "Encerrar sessão", f"Encerrar a(s) sessão(ões) de {user}?",
                       "Encerrar sessão", True, f"Todos os programas dessa sessão serão fechados e dados "
                       f"não salvos serão perdidos.{warn}",
                       "Entendo que os programas abertos serão fechados"):
            return
        for s in n.data:
            rc, out = U.terminate_session(s.id)
            if rc != 0:
                show_errors(self, [out])

    def _menu(self, pos):
        n = self.view.node_at(pos)
        if not n:
            return
        if n.kind == "proc":
            m = process_menu(self.win, n.pids, n.pids[0], n.name)
        else:
            m = QMenu(self)
            m.addAction("Expandir").triggered.connect(lambda: self.view.setExpanded(self.view.indexAt(pos), True))
            if n.data:
                m.addAction("Desconectar (bloquear tela)").triggered.connect(self._lock)
                m.addAction("Encerrar sessão").triggered.connect(self._logoff)
        m.exec(self.view.viewport().mapToGlobal(pos))


# ============================================================ Detalhes
class DetailsTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.head, lay = page(self, "Detalhes")
        self.run_btn = self.head.add(button("▶  Executar nova tarefa", "tool"))
        self.run_btn.clicked.connect(win.open_run_task)
        self.head.add_sep()
        self.end_btn = self.head.add(button("✕  Finalizar tarefa", "tool"))
        self.head.add_sep()
        self.side_btn = self.head.add(button("▥  Painel de detalhes", "tool"))
        self.side_btn.setCheckable(True)
        self.end_btn.clicked.connect(self._end)
        self.cols = [
            Column("name", "Nome", 200, optional=False),
            Column("pid", "PID", 70, "right"),
            Column("status", "Status", 110),
            Column("user", "Usuário", 100),
            Column("cpu", "CPU", 65, "right", lambda v: f"{v:02.0f}"),
            Column("cputime", "Tempo de CPU", 115, "right", fmt_duration),
            Column("mem", "Memória (privada)", 145, "right", lambda v: f"{v // 1024:,} K".replace(",", ".")),
            Column("rss", "Conjunto de trabalho", 130, "right", lambda v: f"{v // 1024:,} K".replace(",", "."),
                   visible=False),
            Column("vms", "Memória virtual", 120, "right", fmt_bytes, visible=False),
            Column("shared", "Memória compartilhada", 130, "right", fmt_bytes, visible=False),
            Column("threads", "Threads", 70, "right"),
            Column("prio", "Prioridade", 110),
            Column("nice", "Nice", 55, "right", visible=False),
            Column("disk", "Disco", 90, "right", fmt_rate, visible=False),
            Column("rb", "Bytes lidos", 100, "right", fmt_bytes, visible=False),
            Column("wb", "Bytes gravados", 100, "right", fmt_bytes, visible=False),
            Column("net", "Rede", 90, "right", fmt_bits, visible=False),
            Column("gpu", "GPU", 60, "right", lambda v: f"{v:02.0f}", visible=False),
            Column("gpumem", "Memória da GPU", 110, "right", fmt_bytes, visible=False),
            Column("ppid", "PID pai", 70, "right", visible=False),
            Column("start", "Iniciado", 120, "right",
                   lambda t: time.strftime("%d/%m %H:%M:%S", time.localtime(t)), visible=False),
            Column("exe", "Caminho", 260, visible=False),
            Column("cmd", "Linha de comando", 400),
        ]
        self.view = DataView(self.cols, "details", tree=False, stretch=True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.view, 1)
        self.side = ProcessSide(win, show_details_button=False)
        self.body_row.addWidget(self.side)
        # Painel de detalhes escondido por padrão; a escolha do usuário fica salva
        self.side_btn.setChecked(QSettings().value("sidepanel/details", "false") == "true")
        self.side_btn.toggled.connect(self._toggle_side)
        fit_side(self)
        self.view.selectionModel().selectionChanged.connect(self._sel_changed)
        self.view.selectionChangedKeys.connect(self._sel_changed)

    def _toggle_side(self, on):
        QSettings().setValue("sidepanel/details", "true" if on else "false")
        fit_side(self)
        if self.side.isVisible() and self.win.last:
            self._side_key = None
            self._sel_changed()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fit_side(self)

    def _sel_changed(self, *_):
        sel = self.view.selected_nodes()
        pids = [n.pids[0] for n in sel]
        key = tuple(pids)
        self.end_btn.setEnabled(bool(pids))
        txt = f"✕  Finalizar tarefa ({len(pids)})" if len(pids) > 1 else "✕  Finalizar tarefa"
        if self.end_btn.full_text() != txt[3:]:
            self.end_btn.setText(txt)
        if key == getattr(self, "_side_key", None):
            return
        self._side_key = key
        label = sel[0].name if len(sel) == 1 else (f"{len(sel)} processos" if sel else "")
        self.side.set_target(pids, pids[0] if pids else 0, label, None)
        if self.win.last is not None:
            self.side.update_snapshot(self.win.last)

    def update_snapshot(self, snap):
        nodes = []
        for p in snap.procs.values():
            st = {"running": "Em execução", "sleeping": "Em espera", "idle": "Ocioso",
                  "stopped": "Suspenso", "zombie": "Zumbi", "disk-sleep": "Aguardando E/S",
                  "tracing-stop": "Depurando"}.get(p.status, p.status)
            nodes.append(Node(key=f"d{p.pid}", name=p.name, kind="proc", pids=[p.pid],
                              icon=proc_icon(p),
                              search=f"{p.name} {p.pid} {p.user} {' '.join(p.cmdline[:3])}".lower(),
                              color=T.WARN if p.status == "stopped" else (T.TEXT_FAINT if p.kernel else ""),
                              values={"pid": p.pid, "status": st, "user": p.user, "cpu": p.cpu,
                                      "cputime": p.cpu_time, "mem": p.mem, "rss": p.rss, "vms": p.vms,
                                      "shared": p.shared, "threads": p.threads,
                                      "prio": A.priority_label(p.nice), "nice": p.nice,
                                      "disk": p.disk_rate, "rb": p.read_bytes, "wb": p.write_bytes,
                                      "net": p.net_rate, "gpu": p.gpu, "gpumem": p.gpu_mem,
                                      "ppid": p.ppid, "start": p.create_time, "exe": p.exe,
                                      "cmd": " ".join(p.cmdline) or f"[{p.name}]"}))
        self.view.set_nodes(nodes)
        if self.side.isVisible():
            self.side.update_snapshot(snap)

    def _end(self):
        pids = [n.pids[0] for n in self.view.selected_nodes()]
        if not pids:
            return
        name = self.view.selected_nodes()[0].name if len(pids) == 1 else f"{len(pids)} processos"
        if self.win.settings.confirm_end and not confirm(
                self, "Finalizar processo", f"Finalizar \"{name}\"?", "Finalizar", True):
            return
        show_errors(self, A.end_task(pids))
        self.win.request_refresh()

    def _menu(self, pos):
        n = self.view.node_at(pos)
        if not n:
            return
        sel = self.view.selected_nodes()
        pids = [x.pids[0] for x in sel] if n in sel else n.pids
        process_menu(self.win, pids, n.pids[0], n.name, is_group=len(pids) > 1).exec(
            self.view.viewport().mapToGlobal(pos))

    def select_pid(self, pid: int) -> None:
        self.view.select_key(f"d{pid}")


# ============================================================ Serviços
class ServicesLoader(QThread):
    done = Signal(list, str, bool)

    def __init__(self, user: bool):
        super().__init__()
        self.user = user

    def run(self):
        svcs, err = S.list_services(self.user)
        self.done.emit(svcs, err, self.user)


class ServicesTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.head, lay = page(self, "Serviços")
        self.scope_sys = button("Sistema", "tool")
        self.scope_user = button("Usuário", "tool")
        grp = QButtonGroup(self)
        for b in (self.scope_sys, self.scope_user):
            b.setCheckable(True)
            grp.addButton(b)
            self.head.add(b)
        self.scope_sys.setChecked(True)
        grp.buttonClicked.connect(lambda *_: self.refresh(force=True))
        self.head.add_sep()
        self.start_btn = self.head.add(button("▶  Iniciar", "tool"))
        self.stop_btn = self.head.add(button("■  Parar", "tool"))
        self.restart_btn = self.head.add(button("⟳  Reiniciar", "tool"))
        self.status_btn = self.head.add(button("☰  Status e log", "tool"))
        self.status_btn.clicked.connect(lambda: self._status())
        self.start_btn.clicked.connect(lambda: self._do("start"))
        self.stop_btn.clicked.connect(lambda: self._do("stop"))
        self.restart_btn.clicked.connect(lambda: self._do("restart"))
        self.cols = [
            Column("name", "Nome", 280, optional=False),
            Column("pid", "PID", 70, "right", lambda v: str(v) if v else ""),
            Column("desc", "Descrição", 340),
            Column("status", "Status", 110),
            Column("startup", "Tipo de inicialização", 150),
            Column("load", "Carregamento", 100, visible=False),
        ]
        self.view = DataView(self.cols, "services", tree=False, stretch=True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.selectionModel().selectionChanged.connect(self._buttons)
        self.view.doubleClicked.connect(lambda *_: self._status())
        lay.addWidget(self.view, 1)
        self.msg = QLabel("")
        self.msg.setObjectName("PageFooter")
        lay.addWidget(self.msg)
        self.loader = None
        self.pending_select = None
        self._loaded_scope = None
        self._buttons()

    @property
    def user(self) -> bool:
        return self.scope_user.isChecked()

    def refresh(self, force: bool = False):
        if self.loader and self.loader.isRunning():
            return
        self.loader = ServicesLoader(self.user)
        self.loader.done.connect(self._loaded)
        self.loader.start()

    def _loaded(self, svcs, err, user):
        if user != self.user:
            return
        nodes = []
        for s in svcs:
            nodes.append(Node(key=f"sv:{s.name}", name=s.name, kind="item", data=s,
                              icon=icons.icon("services", T.GREEN if s.sub == "running" else
                                              T.ERROR if s.active == "failed" else T.TEXT_DIM, 16),
                              color=T.ERROR if s.active == "failed" else "",
                              search=f"{s.name} {s.description} {s.pid}".lower(),
                              values={"pid": s.pid, "desc": s.description, "status": s.status_label,
                                      "startup": s.startup_label, "load": s.load}))
        self.view.set_nodes(nodes)
        running = sum(1 for s in svcs if s.sub == "running")
        failed = sum(1 for s in svcs if s.active == "failed")
        self.msg.setText(err or f"{len(svcs)} serviços · {running} em execução" +
                         (f" · {failed} com falha" if failed else ""))
        if err:
            self.band.show_message(err, "Tentar novamente", lambda: self.refresh(force=True))
        else:
            self.band.dismiss()
        if self.pending_select:
            self.view.select_key(f"sv:{self.pending_select}")
            self.pending_select = None
        self._buttons()

    def _sel(self):
        n = self.view.selected_nodes()
        return n[0].data if n else None

    def _buttons(self, *_):
        s = self._sel()
        run = bool(s and s.active in ("active", "activating", "reloading"))
        self.start_btn.setEnabled(bool(s) and not run)
        self.stop_btn.setEnabled(run)
        self.restart_btn.setEnabled(bool(s))
        self.status_btn.setEnabled(bool(s))

    def _do(self, verb: str):
        s = self._sel()
        if not s:
            return
        labels = dict(stop="Parar", disable="Desabilitar", mask="Desativar (mascarar)")
        if verb in labels and not confirm(
                self, "Serviços", f"{labels[verb]} o serviço {s.name}?", labels[verb], True,
                "Programas que dependem desse serviço podem parar de funcionar.",
                "Entendo que o serviço não poderá ser iniciado até remover a máscara" if verb == "mask" else ""):
            return
        rc, out = S.control(s.name, verb, self.user)
        if rc != 0:
            show_errors(self, [out.strip() or f"Falhou ({rc})."])
        QTimer.singleShot(400, self.refresh)

    def _status(self):
        s = self._sel()
        if s:
            TextDialog(f"Status — {s.name}", S.service_status(s.name, self.user), self).exec()

    def _menu(self, pos):
        n = self.view.node_at(pos)
        if not n:
            return
        s = n.data
        m = QMenu(self)
        m.addAction("Iniciar").triggered.connect(lambda: self._do("start"))
        m.addAction("Parar").triggered.connect(lambda: self._do("stop"))
        m.addAction("Reiniciar").triggered.connect(lambda: self._do("restart"))
        m.addSeparator()
        st = m.addMenu("Tipo de inicialização")
        st.addAction("Automático (habilitar)").triggered.connect(lambda: self._do("enable"))
        st.addAction("Manual (desabilitar)").triggered.connect(lambda: self._do("disable"))
        st.addAction("Desativado (mascarar)").triggered.connect(lambda: self._do("mask"))
        st.addAction("Remover máscara").triggered.connect(lambda: self._do("unmask"))
        m.addSeparator()
        m.addAction(icons.icon("info", T.TEXT, 16), "Status e log").triggered.connect(self._status)
        a = m.addAction(icons.icon("details", T.TEXT, 16), "Ir para detalhes")
        a.setEnabled(bool(s.pid))
        a.triggered.connect(lambda: self.win.goto_details(s.pid))
        m.addAction(icons.icon("search", T.TEXT, 16), "Pesquisar online").triggered.connect(
            lambda: open_path("https://duckduckgo.com/?q=" + s.name + "+systemd"))
        m.addSeparator()
        m.addAction(icons.icon("refresh", T.TEXT, 16), "Atualizar").triggered.connect(self.refresh)
        m.exec(self.view.viewport().mapToGlobal(pos))

    def goto(self, unit: str, user: bool):
        (self.scope_user if user else self.scope_sys).setChecked(True)
        self.pending_select = unit
        self.refresh(force=True)
