"""Aba Desempenho: CPU, memória, discos, rede e GPUs com gráficos de 60 amostras."""
from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QMenu, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core.util import fmt_bits, fmt_bytes, fmt_duration, fmt_freq, fmt_pct, fmt_rate
from . import theme as T
from .graph import Composition, CoreGrid, Graph, MiniGraph


def _lab(text="", kind="", wrap=False) -> QLabel:
    l = QLabel(text)
    if kind:
        l.setProperty("kind", kind)
    l.setWordWrap(wrap)
    return l


def fmt_temp(t: float | None) -> str:
    return "—" if t is None else f"{t:.0f} °C"


def temp_color(label: QLabel, t: float | None) -> None:
    """Amarelo a partir de 70 °C, vermelho a partir de 85 °C."""
    color = T.ERROR if t is not None and t >= 85 else T.WARN if t is not None and t >= 70 else ""
    css = f"color: {color};" if color else ""
    if label.styleSheet() != css:
        label.setStyleSheet(css)




class GraphBox(QWidget):
    """Gráfico com legendas nos cantos (título, máximo, janela de tempo, zero)."""

    def __init__(self, graph: Graph, title: str, top_right: str = "100%", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        row = QHBoxLayout()
        self.title = _lab(title, "dim")
        self.max = _lab(top_right, "dim")
        row.addWidget(self.title)
        self.legend = QHBoxLayout()
        self.legend.setSpacing(14)
        row.addSpacing(16)
        row.addLayout(self.legend)
        row.addStretch(1)
        row.addWidget(self.max)
        lay.addLayout(row)
        self.graph = graph
        lay.addWidget(graph, 1)
        row2 = QHBoxLayout()
        self.span = _lab("60 segundos", "dim")
        row2.addWidget(self.span)
        row2.addStretch(1)
        row2.addWidget(_lab("0", "dim"))
        lay.addLayout(row2)


def _legend_swatch(color: str, dashed: bool) -> QLabel:
    from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
    pm = QPixmap(26, 10)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 2.2)
    if dashed:
        pen.setStyle(Qt.DashLine)
    p.setPen(pen)
    p.drawLine(1, 5, 25, 5)
    p.end()
    lab = QLabel()
    lab.setPixmap(pm)
    return lab


def set_legend(box: "GraphBox", items) -> None:
    for name, color, dashed in items:
        box.legend.addWidget(_legend_swatch(color, dashed))
        t = _lab(name, "dim")
        box.legend.addWidget(t)


class DevicePage(QWidget):
    def __init__(self, title: str, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 10, 18, 10)
        head = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setObjectName("DeviceTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("DeviceSubtitle")
        head.addWidget(self.subtitle)
        outer.addLayout(head)
        self.tools = QHBoxLayout()
        self.tools.addStretch(1)
        outer.addLayout(self.tools)
        self.graphs_lay = QVBoxLayout()
        self.graphs_lay.setSpacing(8)
        outer.addLayout(self.graphs_lay, 1)
        bottom = QBoxLayout(QBoxLayout.LeftToRight)     # vira coluna quando a página fica estreita
        bottom.setSpacing(30)
        self.bottom = bottom
        self.stats = QGridLayout()
        self.stats.setHorizontalSpacing(28)
        self.stats.setVerticalSpacing(2)
        bottom.addLayout(self.stats)
        bottom.addStretch(1)
        self.info_card = QFrame()
        self.info_card.setObjectName("InfoCard")
        self.info_card.setMinimumWidth(340)
        self.kv = QGridLayout(self.info_card)
        self.kv.setContentsMargins(16, 10, 16, 10)
        self.kv.setHorizontalSpacing(18)
        self.kv.setVerticalSpacing(3)
        self.kv.setColumnStretch(1, 1)
        bottom.addWidget(self.info_card, 0, Qt.AlignTop | Qt.AlignRight)
        self.stats.setRowStretch(50, 1)
        bottom.setAlignment(self.stats, Qt.AlignTop)
        outer.addLayout(bottom)
        self._stats: dict[str, QLabel] = {}
        self._kv: dict[str, QLabel] = {}
        self.boxes: list[GraphBox] = []

    def _arrange(self) -> None:
        """Estatísticas e cartão lado a lado; um embaixo do outro se não couberem (layout responsivo)."""
        m = self.layout().contentsMargins()
        need = self.stats.sizeHint().width() + self.bottom.spacing() + self.info_card.sizeHint().width()
        side = self.width() - m.left() - m.right() >= need
        want = QBoxLayout.LeftToRight if side else QBoxLayout.TopToBottom
        if self.bottom.direction() != want:
            self.bottom.setDirection(want)
            self.bottom.setSpacing(30 if side else 12)
            self.bottom.setAlignment(self.info_card, Qt.AlignTop | (Qt.AlignRight if side else Qt.AlignLeft))

    def minimumSizeHint(self):                     # noqa: N802 (API do Qt)
        """Mínimo = a parte mais larga (estatísticas, cartão, gráficos), não estatísticas + cartão."""
        from PySide6.QtCore import QSize
        m = self.layout().contentsMargins()
        w = max(self.stats.minimumSize().width(), self.info_card.minimumWidth(),
                self.graphs_lay.minimumSize().width(), self.tools.minimumSize().width())
        return QSize(w + m.left() + m.right(), super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._arrange()

    def showEvent(self, e):
        super().showEvent(e)
        self._arrange()

    def add_graph(self, graph: Graph, title: str, top_right: str = "100%", stretch: int = 3) -> GraphBox:
        b = GraphBox(graph, title, top_right)
        self.graphs_lay.addWidget(b, stretch)
        self.boxes.append(b)
        return b

    def add_stat(self, key: str, label: str, row: int, col: int) -> None:
        box = QVBoxLayout()
        box.setSpacing(0)
        box.addWidget(_lab(label, "statlabel"))
        v = _lab("—", "stat")
        box.addWidget(v)
        self.stats.addLayout(box, row, col)
        self._stats[key] = v

    # Páginas escondidas não redesenham textos: guardam o último valor e aplicam ao aparecer.
    quiet = False

    def _put(self, label: QLabel, text: str) -> None:
        if self.quiet or not self.isVisible():
            self.__dict__.setdefault("_pending", {})[label] = text
        elif label.text() != text:
            label.setText(text)

    def showEvent(self, e):
        super().showEvent(e)
        for label, text in self.__dict__.pop("_pending", {}).items():
            label.setText(text)

    def set_stat(self, key: str, text: str) -> None:
        self._put(self._stats[key], text)

    def set_kv(self, key: str, value: str) -> None:
        if key not in self._kv:
            r = len(self._kv)
            self.kv.addWidget(_lab(key, "statlabel"), r, 0, Qt.AlignLeft | Qt.AlignTop)
            v = _lab("", "kv")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.kv.addWidget(v, r, 1, Qt.AlignLeft | Qt.AlignTop)
            self._kv[key] = v
        self._put(self._kv[key], value)

    def set_span(self, seconds: float) -> None:
        for b in self.boxes:
            b.span.setText(f"{seconds:.0f} segundos")


class DeviceItem(QWidget):
    def __init__(self, title: str, color: str, max_value=100.0, extra=None):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(10)
        self.mini = MiniGraph(color, max_value, extra)
        lay.addWidget(self.mini)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("ItemTitle")
        self.l1 = QLabel("")
        self.l1.setObjectName("ItemLine")
        self.l2 = QLabel("")
        self.l2.setObjectName("ItemLine")
        col.addWidget(self.title)
        col.addWidget(self.l1)
        col.addWidget(self.l2)
        lay.addLayout(col, 1)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)


class PerformanceTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.cpu_info = win.sampler.cpu
        from .common import page
        self.head, content = page(self, "Desempenho")
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        content.addLayout(lay, 1)
        self.list = QListWidget()
        self.list.setFixedWidth(270)
        self.list.setObjectName("DeviceList")
        lay.addWidget(self.list)
        from .anim import AnimatedStack
        self.stack = AnimatedStack(dx=20)
        lay.addWidget(self.stack, 1)
        self.list.currentRowChanged.connect(lambda r: self.stack.set_index(r) if r >= 0 else None)
        self.devices: dict[str, tuple[DeviceItem, DevicePage, QListWidgetItem]] = {}
        self.order: list[str] = []
        self._build_cpu()
        self._build_mem()
        self.list.setCurrentRow(0)
        self.span = 60.0

    # ---------------------------------------------------------------- páginas
    def _add_device(self, key: str, item_w: DeviceItem, page: DevicePage) -> None:
        it = QListWidgetItem()
        it.setSizeHint(QSize(250, 68))
        # mantém a ordem: CPU, Memória, discos, rede, GPU
        rank = {"cpu": 0, "mem": 1, "disk": 2, "net": 3, "gpu": 4}[key.split(":")[0]]
        pos = len([k for k in self.order if {"cpu": 0, "mem": 1, "disk": 2, "net": 3, "gpu": 4}
                   [k.split(":")[0]] <= rank])
        self.order.insert(pos, key)
        self.list.insertItem(pos, it)
        self.list.setItemWidget(it, item_w)
        self.stack.insertWidget(pos, page)
        page.set_span(getattr(self, "span", 60))
        self.devices[key] = (item_w, page, it)

    def _remove_device(self, key: str) -> None:
        item_w, page, it = self.devices.pop(key)
        row = self.list.row(it)
        self.list.takeItem(row)
        self.stack.removeWidget(page)
        page.deleteLater()
        self.order.remove(key)

    def _build_cpu(self):
        c = self.cpu_info
        item = DeviceItem("CPU", T.C_CPU)
        page = DevicePage("CPU", T.C_CPU)
        page.subtitle.setText(c["model"])
        self.cpu_graph = Graph(T.C_CPU)
        self.cpu_box = page.add_graph(self.cpu_graph, "% de utilização")
        self.cores = CoreGrid(c["logical"], T.C_CPU)
        self.cores_box = page.add_graph(self.cores, "% de utilização em cada processador lógico")
        self.cores_box.graph = None
        self.cores_box.hide()
        # Seletor de visualização: geral / um gráfico por núcleo (processador lógico)
        page.tools.addWidget(_lab("Exibir:", "dim"))
        self.cpu_overall = QPushButton("Utilização geral")
        self.cpu_toggle = QPushButton("Por núcleo")
        grp = QButtonGroup(page)
        for b in (self.cpu_overall, self.cpu_toggle):
            b.setProperty("kind", "tool")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            grp.addButton(b)
            page.tools.addWidget(b)
        self.cpu_overall.setChecked(True)
        self.cpu_toggle.toggled.connect(self._toggle_cores)
        page.setContextMenuPolicy(Qt.CustomContextMenu)
        page.customContextMenuRequested.connect(self._cpu_menu)
        if QSettings().value("cpu_per_core", "false") == "true":
            self.cpu_toggle.setChecked(True)
        for i, (k, l) in enumerate((("util", "Utilização"), ("speed", "Velocidade"),
                                   ("temp", "Temperatura"), ("procs", "Processos"),
                                   ("threads", "Threads"), ("handles", "Identificadores"),
                                   ("uptime", "Tempo de atividade"))):
            page.add_stat(k, l, i // 3, i % 3)
        page.set_kv("Velocidade base", fmt_freq(c["base_mhz"]))
        if c.get("max_mhz") and c["max_mhz"] != c["base_mhz"]:
            page.set_kv("Velocidade máxima", fmt_freq(c["max_mhz"]))
        page.set_kv("Soquetes", str(c["sockets"]))
        page.set_kv("Núcleos", str(c["cores"]))
        page.set_kv("Processadores lógicos", str(c["logical"]))
        page.set_kv("Virtualização", c["virt"])
        page.set_kv("Máquina virtual", c.get("vm", "Não"))
        for lvl in ("l1", "l2", "l3"):
            if c.get(lvl):
                page.set_kv(f"Cache {lvl.upper()}", fmt_bytes(c[lvl]))
        self.cpu_page = page
        self._add_device("cpu", item, page)

    def _toggle_cores(self, on):
        self.cpu_box.setVisible(not on)
        self.cores_box.setVisible(on)
        QSettings().setValue("cpu_per_core", "true" if on else "false")

    def _cpu_menu(self, pos):
        m = QMenu(self)
        sub = m.addMenu("Alterar gráfico para")
        a1 = sub.addAction("Utilização geral")
        a2 = sub.addAction("Processadores lógicos (por núcleo)")
        for a, on in ((a1, not self.cpu_toggle.isChecked()), (a2, self.cpu_toggle.isChecked())):
            a.setCheckable(True)
            a.setChecked(on)
        a1.triggered.connect(lambda: self.cpu_overall.setChecked(True))
        a2.triggered.connect(lambda: self.cpu_toggle.setChecked(True))
        m.exec(self.cpu_page.mapToGlobal(pos))

    def _build_mem(self):
        item = DeviceItem("Memória", T.C_MEM)
        page = DevicePage("Memória", T.C_MEM)
        self.mem_graph = Graph(T.C_MEM)
        self.mem_box = page.add_graph(self.mem_graph, "Uso de memória", "")
        comp_box = QVBoxLayout()
        comp_box.addWidget(_lab("Composição da memória", "dim"))
        self.comp = Composition()
        comp_box.addWidget(self.comp)
        page.graphs_lay.addLayout(comp_box)
        for i, (k, l) in enumerate((("used", "Em uso"), ("avail", "Disponível"),
                                   ("commit", "Confirmada"), ("cached", "Em cache"),
                                   ("swap", "Swap em uso"), ("dirty", "Modificada"))):
            page.add_stat(k, l, i // 2, i % 2)
        self.mem_page = page
        self._add_device("mem", item, page)

    def _ensure_disk(self, idx, d):
        key = f"disk:{d.name}"
        if key in self.devices:
            return self.devices[key]
        item = DeviceItem(f"Disco {idx} ({d.name})", T.C_DISK)
        page = DevicePage(f"Disco {idx} ({d.name})", T.C_DISK)
        # Modelo do disco; se o sistema não informa (só o nome do dispositivo), mostra tipo e tamanho
        page.subtitle.setText(d.model if d.model and d.model != d.name
                              else f"{d.kind} · {fmt_bytes(d.size)}")
        g1 = Graph(T.C_DISK)
        page.add_graph(g1, "Tempo ativo")
        g2 = Graph(T.C_DISK, None, extra=[T.C_DISK_W])
        g2.min_scale = 1024 * 1024
        b2 = page.add_graph(g2, "Taxa de transferência de disco", "", 2)
        set_legend(b2, [("Leitura", T.C_DISK, False), ("Gravação", T.C_DISK_W, True)])
        page.g1, page.g2, page.b2 = g1, g2, b2
        for i, (k, l) in enumerate((("active", "Tempo ativo"), ("resp", "Tempo médio de resposta"),
                                   ("read", "Velocidade de leitura"), ("write", "Velocidade de gravação"))):
            page.add_stat(k, l, i // 2, i % 2)
        self._add_device(key, item, page)
        return self.devices[key]

    def _ensure_net(self, n):
        key = f"net:{n.name}"
        if key in self.devices:
            return self.devices[key]
        item = DeviceItem(f"{n.kind} ({n.name})", T.C_NET, None)
        item.mini.min_scale = 128 * 1024          # piso de ~1 Mbps: tráfego mínimo não vira borrão
        page = DevicePage(n.kind, T.C_NET)
        page.subtitle.setText(n.name)
        g = Graph(T.C_NET, None, extra=[T.C_NET_R])
        g.min_scale = 128 * 1024
        page.b = page.add_graph(g, "Taxa de transferência", "")
        set_legend(page.b, [("Enviar", T.C_NET, False), ("Receber", T.C_NET_R, True)])
        page.g = g
        for i, (k, l) in enumerate((("sent", "Enviar"), ("recv", "Receber"))):
            page.add_stat(k, l, 0, i)
        self._add_device(key, item, page)
        return self.devices[key]

    def _ensure_gpu(self, g):
        key = f"gpu:{g.index}"
        if key in self.devices:
            return self.devices[key]
        item = DeviceItem(f"GPU {g.index}", T.C_GPU)
        page = DevicePage(f"GPU {g.index}", T.C_GPU)
        page.subtitle.setText(g.name)
        page.g1 = Graph(T.C_GPU)
        page.b1 = page.add_graph(page.g1, "Utilização")
        page.g2 = Graph(T.C_GPU, None)
        page.b2 = page.add_graph(page.g2, "Uso de memória dedicada da GPU", "", 1)
        page.g3 = Graph(T.C_GPU, None)
        page.b3 = page.add_graph(page.g3, "Uso de memória compartilhada da GPU", "", 1)
        for i, (k, l) in enumerate((("util", "Utilização"), ("ded", "Memória dedicada da GPU"),
                                   ("shared", "Memória compartilhada"), ("temp", "Temperatura"),
                                   ("clock", "Clock"), ("power", "Energia"))):
            page.add_stat(k, l, i // 2, i % 2)
        self._add_device(key, item, page)
        return self.devices[key]

    def set_span(self, seconds: float) -> None:
        self.span = seconds
        for _i, page, _it in self.devices.values():
            page.set_span(seconds)

    # ---------------------------------------------------------------- atualização
    def update_snapshot(self, s, visible: bool = True) -> None:
        for _item, page, _it in self.devices.values():
            page.quiet = not visible
        # CPU
        item, page, _ = self.devices["cpu"]
        self.cpu_graph.push(s.cpu_total)
        self.cores.push(s.cpu_cores)
        item.mini.push(s.cpu_total)
        temp = s.cpu_temp
        item.l1.setText(f"{fmt_pct(s.cpu_total, 0)}  {fmt_freq(s.cpu_freq)}")
        item.l2.setText(fmt_temp(temp) if temp is not None else "")
        page.set_stat("util", fmt_pct(s.cpu_total, 0))
        page.set_stat("temp", fmt_temp(temp) if temp is not None else "—")
        temp_color(page._stats["temp"], temp)
        page.set_stat("speed", fmt_freq(s.cpu_freq))
        page.set_stat("procs", str(s.n_procs))
        page.set_stat("threads", str(s.n_threads))
        page.set_stat("handles", str(s.n_handles))
        page.set_stat("uptime", fmt_duration(s.uptime))
        # Memória
        m, mi = s.mem, s.meminfo
        used = m.total - m.available
        item, page, _ = self.devices["mem"]
        self.mem_graph.max_value = m.total
        self.mem_graph.push(used)
        item.mini.max_value = m.total
        item.mini.push(used)
        self.mem_box.max.setText(fmt_bytes(m.total))
        page.subtitle.setText(f"{fmt_bytes(m.total)} RAM")
        item.l1.setText(f"{fmt_bytes(used)}/{fmt_bytes(m.total)} ({used / m.total * 100:.0f}%)")
        page.set_stat("used", fmt_bytes(used))
        page.set_stat("avail", fmt_bytes(m.available))
        commit, limit = mi.get("Committed_AS", 0), mi.get("CommitLimit", 0)
        page.set_stat("commit", f"{fmt_bytes(commit)}/{fmt_bytes(limit)}")
        cached = getattr(m, "cached", 0) + getattr(m, "buffers", 0)
        page.set_stat("cached", fmt_bytes(cached))
        page.set_stat("swap", f"{fmt_bytes(s.swap.used)}/{fmt_bytes(s.swap.total)}"
                      if s.swap.total else "Sem swap")
        dirty = mi.get("Dirty", 0) + mi.get("Writeback", 0)
        page.set_stat("dirty", fmt_bytes(dirty))
        page.set_kv("Total", fmt_bytes(m.total))
        page.set_kv("Compartilhada", fmt_bytes(getattr(m, "shared", 0)))
        page.set_kv("Buffers", fmt_bytes(getattr(m, "buffers", 0)))
        page.set_kv("Slab (kernel)", fmt_bytes(mi.get("Slab", 0)))
        page.set_kv("Tabelas de página", fmt_bytes(mi.get("PageTables", 0)))
        if mi.get("Zswap"):
            page.set_kv("Compactada (zswap)", fmt_bytes(mi.get("Zswap", 0)))
        page.set_kv("Hardware reservado", fmt_bytes(max(0, self._installed_ram() - m.total))
                    if self._installed_ram() else "—")
        t = m.total or 1
        free = getattr(m, "free", 0)
        inuse = max(0, used - dirty)
        self.comp.set_parts([
            (inuse / t, T.C_MEM_PARTS[0], f"Em uso: {fmt_bytes(inuse)}"),
            (dirty / t, T.C_MEM_PARTS[1], f"Modificada: {fmt_bytes(dirty)}"),
            (max(0, m.available - free) / t, T.C_MEM_PARTS[2], f"Em espera / cache: {fmt_bytes(max(0, m.available - free))}"),
            (free / t, T.BG_PANEL, f"Livre: {fmt_bytes(free)}"),
        ])
        # Discos
        seen = set()
        for idx, d in enumerate(s.disks):
            key = f"disk:{d.name}"
            seen.add(key)
            item, page, _ = self._ensure_disk(idx, d)
            page.g1.push(d.active)
            page.g2.push(d.read_rate, d.write_rate)
            page.b2.max.setText(fmt_rate(page.g2.current_max()))
            item.mini.push(d.active)
            item.l1.setText(d.kind)
            item.l2.setText(fmt_pct(d.active, 0))
            page.set_stat("active", fmt_pct(d.active, 0))
            page.set_stat("resp", f"{d.resp_ms:.1f} ms".replace(".", ","))
            page.set_stat("read", fmt_rate(d.read_rate))
            page.set_stat("write", fmt_rate(d.write_rate))
            page.set_kv("Capacidade", fmt_bytes(d.size))
            page.set_kv("Formatado", fmt_bytes(d.formatted) if d.formatted else "—")
            page.set_kv("Disco do sistema", "Sim" if d.system else "Não")
            page.set_kv("Arquivo de paginação (swap)", "Sim" if d.swap else "Não")
            page.set_kv("Tipo", d.kind)
            page.set_kv("Montado em", ", ".join(d.mounts[:4]) + ("…" if len(d.mounts) > 4 else "")
                        if d.mounts else "—")
        # Rede
        for n in s.nets:
            key = f"net:{n.name}"
            seen.add(key)
            item, page, _ = self._ensure_net(n)
            page.g.push(n.sent_rate, n.recv_rate)
            page.b.max.setText(fmt_bits(page.g.current_max()))
            item.mini.push(n.sent_rate + n.recv_rate)
            item.l1.setText(f"↑ {fmt_bits(n.sent_rate)}" if n.up else "Desconectado")
            item.l2.setText(f"↓ {fmt_bits(n.recv_rate)}" if n.up else "")
            page.set_stat("sent", fmt_bits(n.sent_rate))
            page.set_stat("recv", fmt_bits(n.recv_rate))
            page.set_kv("Nome do adaptador", n.name)
            page.set_kv("Tipo de conexão", n.kind)
            page.set_kv("Estado", "Conectado" if n.up else "Desconectado")
            page.set_kv("Velocidade do link", f"{n.speed_mbps} Mbps" if n.speed_mbps > 0 else "—")
            if n.signal is not None:
                page.set_kv("Qualidade do sinal", f"{n.signal}%")
            page.set_kv("Endereço IPv4", n.ipv4 or "—")
            page.set_kv("Endereço IPv6", n.ipv6 or "—")
            page.set_kv("Endereço MAC", n.mac or "—")
            page.set_kv("Total enviado", fmt_bytes(n.total_sent))
            page.set_kv("Total recebido", fmt_bytes(n.total_recv))
        # GPUs
        for g in s.gpus:
            key = f"gpu:{g.index}"
            seen.add(key)
            item, page, _ = self._ensure_gpu(g)
            page.subtitle.setText(g.name)
            page.g1.push(g.util or 0)
            item.mini.push(g.util or 0)
            item.l1.setText(g.name[:30])
            item.l2.setText((fmt_pct(g.util, 0) if g.util is not None else "—") +
                            (f"  ({g.temp:.0f} °C)" if g.temp is not None else ""))
            page.b2.setVisible(bool(g.vram_total))
            page.b3.setVisible(bool(g.shared_total))
            if g.vram_total:
                page.g2.max_value = g.vram_total
                page.g2.push(g.vram_used or 0)
                page.b2.max.setText(fmt_bytes(g.vram_total))
            if g.shared_total:
                page.g3.max_value = g.shared_total
                page.g3.push(g.shared_used or 0)
                page.b3.max.setText(fmt_bytes(g.shared_total))
            page.set_stat("util", fmt_pct(g.util, 0) if g.util is not None else "—")
            page.set_stat("ded", f"{fmt_bytes(g.vram_used)}/{fmt_bytes(g.vram_total)}"
                          if g.vram_total else "—")
            page.set_stat("shared", f"{fmt_bytes(g.shared_used)}/{fmt_bytes(g.shared_total)}"
                          if g.shared_total else "—")
            page.set_stat("temp", fmt_temp(g.temp))
            temp_color(page._stats["temp"], g.temp)
            page.set_stat("clock", f"{g.freq_mhz:.0f} MHz" if g.freq_mhz else "—")
            page.set_stat("power", f"{g.power_w:.1f} W".replace(".", ",") if g.power_w else "—")
            page.set_kv("Driver", g.driver or "—")
            page.set_kv("Versão do driver", g.driver_version or "—")
            page.set_kv("Local PCI", g.pci)
        for key in [k for k in self.devices if k.split(":")[0] in ("disk", "net", "gpu") and k not in seen]:
            self._remove_device(key)

    _ram_cache = None

    def _installed_ram(self) -> int:
        """Soma dos blocos de memória do sistema (/sys/devices/system/memory)."""
        if self._ram_cache is None:
            import glob
            from ..core.util import read_file
            try:
                bs = int(read_file("/sys/devices/system/memory/block_size_bytes"), 16)
                n = len(glob.glob("/sys/devices/system/memory/memory*"))
                self._ram_cache = bs * n
            except ValueError:
                self._ram_cache = 0
        return self._ram_cache
