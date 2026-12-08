"""Aba Processos: aplicativos, processos em segundo plano e do sistema, agrupados."""
from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core import actions as A
from ..core.collector import MY_UID
from ..core.util import fmt_bits, fmt_bytes, fmt_pct, fmt_rate
from . import icons
from .common import button, confirm, page, process_menu, show_errors
from .side import ProcessSide, fit_side
from .dataview import Column, DataView, Node
from . import theme as T

STATUS = {"stopped": "Suspenso", "zombie": "Zumbi", "disk-sleep": "Aguardando E/S",
          "tracing-stop": "Depurando", "dead": "Encerrado"}


def proc_status(p) -> str:
    s = STATUS.get(p.status, "")
    if s == "Suspenso":
        return "⏸ Suspenso"
    if not s and p.nice >= 19:
        s = "◐ Eficiência"
    return s


def proc_icon(p):
    """Ícone do tema do sistema com o nome do processo; senão a engrenagem discreta."""
    return icons.process_icon(p.name, p.kernel)


class ProcessesTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.mem_pct = False
        self.head, lay = page(self, "Processos")
        self.run_btn = self.head.add(button("▶  Executar nova tarefa", "tool"))
        self.run_btn.clicked.connect(win.open_run_task)
        self.head.add_sep()
        self.end_btn = self.head.add(button("✕  Finalizar tarefa", "tool"))
        self.end_btn.clicked.connect(self.end_selected)
        self.eff_btn = self.head.add(button("◐  Modo de eficiência", "tool"))
        self.eff_btn.clicked.connect(self.toggle_efficiency)
        self.head.add_sep()
        self.side_btn = self.head.add(button("▥  Painel de detalhes", "tool"))
        self.side_btn.setCheckable(True)
        self.cols = [
            Column("name", "Nome", 300, optional=False),
            Column("type", "Tipo", 120, visible=False),
            Column("status", "Status", 125),
            Column("pid", "PID", 70, "right", visible=False),
            Column("pname", "Nome do processo", 140, visible=False),
            Column("user", "Usuário", 100, visible=False),
            Column("cmd", "Linha de comando", 300, visible=False),
            Column("cpu", "CPU", 80, "right", fmt_pct, heat=60),
            Column("mem", "Memória", 100, "right", self._fmt_mem, heat=2 * 1024 ** 3),
            Column("disk", "Disco", 90, "right", fmt_rate, heat=50 * 1024 ** 2),
            Column("net", "Rede", 95, "right", fmt_bits, heat=5 * 1024 ** 2),
            Column("gpu", "GPU", 70, "right", fmt_pct, heat=60),
            Column("gpumem", "Memória da GPU", 110, "right", fmt_bytes, heat=2 * 1024 ** 3,
                   visible=False),
        ]
        self.view = DataView(self.cols, "processes", tree=True, stretch=True)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.context_menu)
        self.view.selectionChangedKeys.connect(self._update_buttons)
        self.view.selectionModel().selectionChanged.connect(self._update_buttons)
        lay.addWidget(self.view, 1)
        self.side = ProcessSide(win)
        self.body_row.addWidget(self.side)
        # Painel de detalhes escondido por padrão; a escolha do usuário fica salva
        self.side_btn.setChecked(QSettings().value("sidepanel/processes", "false") == "true")
        self.side_btn.toggled.connect(self._toggle_side)
        fit_side(self)
        self.grouped = True
        self.total_mem = 1
        self._update_buttons()

    def _fmt_mem(self, v):
        if self.mem_pct:
            return fmt_pct(v / self.total_mem * 100)
        return fmt_bytes(v)

    # ----------------------------------------------------------------
    def _values(self, procs) -> dict:
        return {"cpu": sum(p.cpu for p in procs), "mem": sum(p.mem for p in procs),
                "disk": sum(p.disk_rate or 0 for p in procs), "net": sum(p.net_rate for p in procs),
                "gpu": min(100.0, sum(p.gpu for p in procs)), "gpumem": sum(p.gpu_mem for p in procs)}

    def _leaf(self, p, kind_label: str) -> Node:
        v = self._values([p])
        v.update(pid=p.pid, status=proc_status(p), pname=p.name, user=p.user,
                 cmd=" ".join(p.cmdline), type=kind_label)
        return Node(key=f"p{p.pid}", name=p.name, values=v, kind="proc", pids=[p.pid],
                    icon=proc_icon(p),
                    search=f"{p.name} {p.pid} {' '.join(p.cmdline[:2])}".lower(),
                    color=T.WARN if p.status == "stopped" else "")

    def _by_name(self, procs, kind_label: str, prefix: str) -> list[Node]:
        names = defaultdict(list)
        for p in procs:
            names[p.name].append(p)
        out = []
        for name, ps in names.items():
            if len(ps) == 1:
                out.append(self._leaf(ps[0], kind_label))
                continue
            v = self._values(ps)
            v.update(type=kind_label, pname=name, user=ps[0].user,
                     status="⏸ Suspenso" if all(p.status == "stopped" for p in ps) else "")
            ps.sort(key=lambda p: p.pid)
            out.append(Node(key=f"{prefix}:{name}", name=f"{name} ({len(ps)})", values=v,
                            kind="app", pids=[p.pid for p in ps],
                            icon=proc_icon(ps[0]),
                            children=[self._leaf(p, kind_label) for p in ps],
                            search=f"{name} " + " ".join(str(p.pid) for p in ps)))
        return out

    def update_snapshot(self, snap) -> None:
        self.total_mem = snap.mem.total or 1
        procs = snap.procs
        apps_nodes = []
        in_app = set()
        for g in snap.apps:
            ps = [procs[pid] for pid in g.pids if pid in procs]
            in_app.update(g.pids)
            root = procs.get(g.root)
            v = self._values(ps)
            v.update(type="Aplicativo", pid=g.root, pname=root.name if root else "",
                     user=root.user if root else "", cmd=" ".join(root.cmdline) if root else "",
                     status="⏸ Suspenso" if ps and all(p.status == "stopped" for p in ps)
                     else ("◐ Eficiência" if ps and all(p.nice >= 19 for p in ps) else ""))
            ps.sort(key=lambda p: (p.pid != g.root, p.pid))
            apps_nodes.append(Node(
                key=f"a{g.root}", name=f"{g.name} ({len(ps)})" if len(ps) > 1 else g.name,
                values=v, kind="app", pids=[p.pid for p in ps], icon=icons.app_icon_for(g.icon),
                children=[self._leaf(p, "Aplicativo") for p in ps] if len(ps) > 1 else [],
                search=(g.name + " " + " ".join(f"{p.name} {p.pid}" for p in ps)).lower(),
                bold=False))
        bg = [p for p in procs.values() if p.pid not in in_app and p.uid == MY_UID and not p.kernel]
        system = [p for p in procs.values() if p.pid not in in_app and p.uid != MY_UID and not p.kernel]
        kernel = [p for p in procs.values() if p.kernel]
        if not self.grouped:
            nodes = apps_nodes + self._by_name(bg, "Segundo plano", "b") + \
                self._by_name(system, "Sistema", "s")
            self.view.set_nodes(nodes)
        else:
            groups = []
            for order, (title, children, key) in enumerate((
                    ("Aplicativos", apps_nodes, "g:apps"),
                    ("Processos em segundo plano", self._by_name(bg, "Segundo plano", "b"), "g:bg"),
                    ("Processos do sistema", self._by_name(system, "Sistema", "s"), "g:sys"))):
                if key == "g:sys" and kernel:
                    kv = self._values(kernel)
                    kv["type"] = "Kernel"
                    children.append(Node(key="k:all", name=f"Threads do kernel ({len(kernel)})",
                                         values=kv, kind="app", pids=[],
                                         icon=icons.icon("cog", T.TEXT_FAINT, 16),
                                         children=[self._leaf(p, "Kernel") for p in kernel],
                                         search="kernel kworker"))
                n_items = len(children)
                groups.append(Node(key=key, name=f"{title} ({n_items})", kind="group", order=order,
                                   children=children))
            self.view.set_nodes(groups, expand_default={"g:apps", "g:bg", "g:sys"})
        mem_used = snap.mem.total - snap.mem.available
        self.view.model_.set_header_extra({
            "cpu": fmt_pct(snap.cpu_total, 0),
            "mem": fmt_pct(mem_used / self.total_mem * 100, 0),
            "disk": fmt_pct(max((d.active for d in snap.disks), default=0), 0),
            "net": fmt_bits(snap.net_total_rate),
            "gpu": fmt_pct(snap.gpu_max, 0) if snap.gpu_max is not None else "—",
        })
        if self.side.isVisible():
            self.side.update_snapshot(snap)

    # ---------------------------------------------------------------- ações
    def _selected(self):
        nodes = [n for n in self.view.selected_nodes() if n.kind != "group"]
        pids, label = [], ""
        for n in nodes:
            pids.extend(n.pids)
            label = label or n.name
        return nodes, list(dict.fromkeys(pids)), label

    def _update_buttons(self, *_):
        nodes, pids, label = self._selected()
        self.end_btn.setEnabled(bool(pids))
        self.eff_btn.setEnabled(bool(pids))
        txt = f"✕  Finalizar tarefa ({len(nodes)})" if len(nodes) > 1 else "✕  Finalizar tarefa"
        if self.end_btn.full_text() != txt[3:]:
            self.end_btn.setText(txt)
        key = (tuple(pids), label)
        if key != getattr(self, "_side_key", None):
            self._side_key = key
            n = nodes[0] if nodes else None
            self.side.set_target(pids, n.pids[0] if n and n.pids else 0,
                                 (label if len(nodes) == 1 else f"{len(nodes)} itens") if nodes else "",
                                 n.icon if n else None)
            if self.win.last is not None:
                self.side.update_snapshot(self.win.last)

    def _toggle_side(self, on):
        QSettings().setValue("sidepanel/processes", "true" if on else "false")
        fit_side(self)
        if self.side.isVisible() and self.win.last:
            self._side_key = None
            self._update_buttons()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fit_side(self)

    def end_selected(self):
        nodes, pids, label = self._selected()
        if not pids:
            return
        if len(nodes) > 1:
            label = f"{len(nodes)} itens"
        if self.win.settings.confirm_end and not confirm(
                self, "Finalizar tarefa", f"Finalizar \"{label}\"?", "Finalizar", True,
                "Dados não salvos nesse programa serão perdidos."):
            return
        show_errors(self, A.end_task(pids))
        self.win.request_refresh()

    def toggle_efficiency(self):
        nodes, pids, _ = self._selected()
        if not pids:
            return
        on = not A.is_efficiency(pids[0])
        show_errors(self, A.efficiency(pids, on))
        self.win.request_refresh()

    def context_menu(self, pos):
        n = self.view.node_at(pos)
        if n is None or n.kind == "group":
            return
        nodes, pids, label = self._selected()
        if n not in nodes:
            pids, label, nodes = n.pids, n.name, [n]
        if not pids:
            return
        m = process_menu(self.win, pids, pids[0], label, is_group=len(pids) > 1)
        m.addSeparator()
        if n.children:
            exp = self.view.isExpanded(self.view.currentIndex())
            m.addAction("Recolher" if exp else "Expandir").triggered.connect(
                lambda: self.view.setExpanded(self.view.currentIndex(), not exp))
        vm = m.addMenu("Valores de recursos")
        a = vm.addAction("Memória em porcentagem")
        a.setCheckable(True)
        a.setChecked(self.mem_pct)
        a.toggled.connect(self._set_mem_pct)
        a = m.addAction("Agrupar por tipo")
        a.setCheckable(True)
        a.setChecked(self.grouped)
        a.toggled.connect(self._set_grouped)
        m.exec(self.view.viewport().mapToGlobal(pos))

    def _set_mem_pct(self, on):
        self.mem_pct = on
        self.view.viewport().update()

    def _set_grouped(self, on):
        self.grouped = on
        self.view.setRootIsDecorated(True)
        self.win.request_refresh()

    def set_filter(self, text: str) -> None:
        self.view.set_filter(text)
