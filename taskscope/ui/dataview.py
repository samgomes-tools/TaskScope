"""Modelo em árvore genérico + visão com ordenação, filtro, colunas configuráveis e estado preservado."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from PySide6.QtCore import (QAbstractItemModel, QModelIndex, QSettings, QSortFilterProxyModel, Qt,
                            Signal)
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QMenu, QStyle,
                               QStyledItemDelegate, QTreeView)

from .common import heat
from . import theme as T


@dataclass
class Column:
    key: str
    title: str
    width: int = 90
    align: str = "left"            # left / right
    fmt: Callable[[Any], str] | None = None
    heat: float | None = None      # escala do mapa de calor
    visible: bool = True
    optional: bool = True


@dataclass(eq=False)
class Node:
    key: str
    name: str
    values: dict = field(default_factory=dict)
    kind: str = "proc"             # group / app / proc / item
    icon: Any = None
    children: list = field(default_factory=list)
    pids: list = field(default_factory=list)
    order: int = 0
    search: str = ""
    color: str = ""
    bold: bool = False
    data: Any = None
    parent: "Node | None" = None
    row: int = 0


def status_colors() -> list[tuple[str, str]]:
    """Palavra do status → cor (positiva/neutra/negativa do esquema de cores do KDE)."""
    return [("Suspenso", T.WARN), ("Eficiência", T.GREEN), ("Zumbi", T.ERROR),
            ("Falhou", T.ERROR), ("Aguardando E/S", T.WARN), ("Em execução", T.GREEN),
            ("Desabilitado", T.TEXT_DIM), ("Habilitado", T.GREEN)]


class SelectionAwareDelegate(QStyledItemDelegate):
    """Linha selecionada: uma única cor de seleção contínua na linha inteira (sem o fundo de carga)."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if option.state & QStyle.State_Selected:
            option.backgroundBrush = QBrush()


class TreeModel(QAbstractItemModel):
    def __init__(self, columns: list[Column], parent=None):
        super().__init__(parent)
        self.columns = columns
        self.root = Node("root", "root")
        self.header_extra: dict[str, str] = {}
        self.by_key: dict[str, Node] = {}

    # estrutura
    def set_nodes(self, nodes: list[Node]) -> None:
        self.beginResetModel()
        self.root.children = nodes
        self.by_key = {}
        stack = [self.root]
        while stack:
            par = stack.pop()
            for i, n in enumerate(par.children):
                n.parent, n.row = par, i
                self.by_key[n.key] = n
                if n.children:
                    stack.append(n)
        self.endResetModel()

    def index_of(self, n: Node) -> QModelIndex:
        return self.createIndex(n.row, 0, n)

    def node(self, index: QModelIndex) -> Node:
        return index.internalPointer() if index.isValid() else self.root

    def index(self, row, column, parent=QModelIndex()):
        par = self.node(parent)
        if 0 <= row < len(par.children):
            return self.createIndex(row, column, par.children[row])
        return QModelIndex()

    def parent(self, index):
        if not index.isValid():
            return QModelIndex()
        n: Node = index.internalPointer()
        par = n.parent
        if par is None or par is self.root:
            return QModelIndex()
        return self.createIndex(par.row, 0, par)

    def rowCount(self, parent=QModelIndex()):
        if parent.column() > 0:
            return 0
        return len(self.node(parent).children)

    def columnCount(self, parent=QModelIndex()):
        return len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation != Qt.Horizontal:
            return None
        col = self.columns[section]
        if role == Qt.DisplayRole:
            extra = self.header_extra.get(col.key)
            title = col.title
            return f"{extra}\n{title}" if extra else title
        if role == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if col.align == "right" else Qt.AlignLeft) | Qt.AlignVCenter)
        return None

    def set_header_extra(self, extra: dict) -> None:
        if extra != self.header_extra:
            self.header_extra = extra
            self.headerDataChanged.emit(Qt.Horizontal, 0, len(self.columns) - 1)

    # Constantes reaproveitadas (criar QColor/QFont a cada célula custava caro)
    _GROUP_FG = None
    _BOLD = None
    _colors: dict = {}

    def _consts(self):
        if TreeModel._BOLD is None:
            TreeModel._GROUP_FG = QColor(T.LINK)
            from . import theme
            f = QFont()
            f.setPointSizeF(theme.LIST_PT)
            f.setBold(True)
            TreeModel._BOLD = f
        if not hasattr(self, "_aligns"):
            self._aligns = [int((Qt.AlignRight if c.align == "right" else Qt.AlignLeft) | Qt.AlignVCenter)
                            for c in self.columns]

    def data(self, index, role=Qt.DisplayRole):
        n: Node = index.internalPointer()
        if n is None:
            return None
        c = index.column()
        if role == Qt.DisplayRole:
            cache = n.__dict__.setdefault("_disp", {})
            if c in cache:
                return cache[c]
            col = self.columns[c]
            if col.key == "name":
                txt = n.name
            elif n.kind == "group" and col.key not in n.values:
                txt = ""
            else:
                v = n.values.get(col.key)
                txt = "" if v is None else (col.fmt(v) if col.fmt else str(v))
            cache[c] = txt
            return txt
        if role == Qt.TextAlignmentRole:
            self._consts()
            return self._aligns[c]
        if role == Qt.DecorationRole:
            return n.icon if c == 0 else None
        if role == Qt.BackgroundRole:
            col = self.columns[c]
            if col.heat and n.kind != "group":
                v = n.values.get(col.key)
                if isinstance(v, (int, float)):
                    return heat(v, col.heat)
            return None
        if role == Qt.ForegroundRole:
            if self.columns[c].key == "status" and n.kind != "group":
                txt = n.values.get("status") or ""
                for word, col in status_colors():
                    if word in txt:
                        qc = TreeModel._colors.get(col)
                        if qc is None:
                            qc = TreeModel._colors[col] = QColor(col)
                        return qc
            if n.kind == "group":
                self._consts()
                return TreeModel._GROUP_FG
            if n.color:
                qc = TreeModel._colors.get(n.color)
                if qc is None:
                    qc = TreeModel._colors[n.color] = QColor(n.color)
                return qc
            return None
        if role == Qt.FontRole:
            if n.kind == "group" or n.bold:
                self._consts()
                return TreeModel._BOLD
            return None
        if role == Qt.ToolTipRole:
            if c == 0 and n.data is not None and getattr(n.data, "tip", None):
                return n.data.tip
            txt = self.data(index, Qt.DisplayRole)
            return txt if isinstance(txt, str) and len(txt) > 28 else None
        if role == Qt.UserRole:
            col = self.columns[c]
            return n.name.lower() if col.key == "name" else n.values.get(col.key)
        return None


class Proxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.setSortRole(Qt.UserRole)
        self.setRecursiveFilteringEnabled(True)
        self.setDynamicSortFilter(False)

    def set_text(self, t: str) -> None:
        if hasattr(self, "beginFilterChange"):       # Qt ≥ 6.9
            self.beginFilterChange()
            self.text = t.strip().lower()
            self.endFilterChange()
        else:
            self.text = t.strip().lower()
            self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        if not self.text:
            return True
        m: TreeModel = self.sourceModel()
        idx = m.index(row, 0, parent)
        n = m.node(idx)
        # Só números: procura o PID exato (antes "12" achava também 112, 1203, linhas de comando...)
        pid = int(self.text) if self.text.isdigit() else None
        while n is not None and n is not m.root:
            if n.kind != "group":
                if pid is not None:
                    if pid in n.pids or n.values.get("pid") == pid or self.text in n.name.lower():
                        return True
                elif self.text in (n.search or n.name.lower()):
                    return True
            n = n.parent
        return False


class DataView(QTreeView):
    """QTreeView que preserva expansão, seleção e rolagem a cada atualização."""


    selectionChangedKeys = Signal()

    def __init__(self, columns: list[Column], name: str, tree: bool = True, stretch: bool = False,
                 parent=None):
        super().__init__(parent)
        self.name = name
        self.model_ = TreeModel(columns, self)
        self.proxy = Proxy(self)
        self.proxy.setSourceModel(self.model_)
        self.setModel(self.proxy)
        self.setItemDelegate(SelectionAwareDelegate(self))
        self.empty = QLabel(self.viewport())
        self.empty.setObjectName("EmptyState")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.hide()
        # Ordenação feita em Python (sorted com chave) antes de entregar ao modelo:
        # o comparador do QSortFilterProxyModel chamava Python milhares de vezes por segundo.
        self.setSortingEnabled(False)
        self.sort_col, self.sort_order = 0, Qt.AscendingOrder
        self._nodes: list[Node] = []
        self._expand_default: set[str] | None = None
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(tree)
        self.setItemsExpandable(tree)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAllColumnsShowFocus(True)
        self.setIndentation(18 if tree else 4)
        self.setExpandsOnDoubleClick(True)
        h = self.header()
        h.setSectionsMovable(True)
        h.setStretchLastSection(False)
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setContextMenuPolicy(Qt.CustomContextMenu)
        h.customContextMenuRequested.connect(self._header_menu)
        h.setMinimumHeight(44 if any(c.heat for c in columns) else 28)
        h.setSectionsClickable(True)
        h.setSortIndicatorShown(True)
        for i, c in enumerate(columns):
            self.setColumnWidth(i, c.width)
        h.setSectionResizeMode(0, QHeaderView.Interactive)
        self.expanded_keys: set[str] = set()
        self.expanded.connect(lambda idx: self.expanded_keys.add(self._key(idx)))
        self.collapsed.connect(lambda idx: self.expanded_keys.discard(self._key(idx)))
        # Coluna Nome ocupa o espaço livre até o usuário redimensioná-la à mão
        self._stretch = stretch
        self._fitting = False
        self.user_sized = QSettings().value(f"usersized/{name}", "false") == "true"
        h.setMinimumSectionSize(40)
        self._restore_columns()
        # Depois do restoreState: layouts salvos por versões antigas tinham o Nome em modo "Stretch",
        # que impedia redimensionar à mão.
        for i in range(len(columns)):
            h.setSectionResizeMode(i, QHeaderView.Interactive)
        h.sectionResized.connect(self._on_section_resized)
        h.sortIndicatorChanged.connect(self._on_sort_changed)
        # A barra de rolagem vertical aparece/some: reajusta o Nome para não surgir rolagem horizontal
        from PySide6.QtCore import QTimer
        self.verticalScrollBar().rangeChanged.connect(lambda *_: QTimer.singleShot(0, self._fit_name))
        h.setSortIndicator(self.sort_col, self.sort_order)
        self._first = True

    @property
    def columns(self):
        return self.model_.columns

    def _key(self, proxy_idx) -> str:
        return self.model_.node(self.proxy.mapToSource(proxy_idx)).key

    def _restore_columns(self) -> None:
        s = QSettings()
        state = s.value(f"cols/{self.name}")
        hidden = s.value(f"hidden/{self.name}")
        if state is not None:
            self.header().restoreState(state)
        if hidden is not None:
            hidden = set(hidden if isinstance(hidden, list) else [hidden])
        for i, c in enumerate(self.columns):
            vis = (c.key not in hidden) if hidden is not None else c.visible
            self.setColumnHidden(i, not vis)
        if state is not None:
            self.sort_col = self.header().sortIndicatorSection()
            self.sort_order = self.header().sortIndicatorOrder()
            if not (0 <= self.sort_col < len(self.columns)):
                self.sort_col, self.sort_order = 0, Qt.AscendingOrder
        # Migração única (1.3.0): colunas salvas mais estreitas que o novo padrão são alargadas uma vez
        s = QSettings()
        if state is not None and int(s.value(f"layoutrev/{self.name}", 1)) < 2:
            for i, c in enumerate(self.columns):
                if i and self.columnWidth(i) < c.width:
                    self.setColumnWidth(i, c.width)
        s.setValue(f"layoutrev/{self.name}", 2)
        # Nenhuma coluna mais estreita que o título
        from PySide6.QtGui import QFont, QFontMetrics
        f = QFont(self.header().font())
        from . import theme
        f.setPointSizeF(max(8.0, theme.LIST_PT - 1) + 0.5)
        fm = QFontMetrics(f)
        for i, c in enumerate(self.columns):
            need = fm.horizontalAdvance(c.title) + 26
            if self.columnWidth(i) < need:
                self.setColumnWidth(i, need)

    NAME_MIN = 200

    def sortByColumn(self, col: int, order=Qt.AscendingOrder) -> None:   # compatível com a API do Qt
        self.header().setSortIndicator(col, order)

    def _on_sort_changed(self, col: int, order) -> None:
        self.sort_col, self.sort_order = col, order
        if self._nodes:
            self.set_nodes(self._nodes)

    def _sorted(self, nodes: list[Node]) -> list[Node]:
        if not nodes:
            return nodes
        key = self.columns[self.sort_col].key if 0 <= self.sort_col < len(self.columns) else "name"
        desc = self.sort_order == Qt.DescendingOrder
        if all(n.kind == "group" for n in nodes):
            out = sorted(nodes, key=lambda n: n.order)          # grupos ficam sempre na ordem fixa
        else:
            if key == "name":
                out = sorted(nodes, key=lambda n: n.name.lower(), reverse=desc)
            else:
                have = [n for n in nodes if n.values.get(key) is not None]
                none = [n for n in nodes if n.values.get(key) is None]
                try:
                    have.sort(key=lambda n: n.values[key], reverse=desc)
                except TypeError:
                    have.sort(key=lambda n: str(n.values[key]), reverse=desc)
                out = have + none
        for n in out:
            if n.children:
                n.children = self._sorted(n.children)
        return out

    def _on_section_resized(self, logical: int, _old: int, _new: int) -> None:
        if self._fitting:
            return
        if logical == 0 and self._stretch and not self.user_sized:
            self.user_sized = True                          # o usuário escolheu a largura do Nome
            QSettings().setValue(f"usersized/{self.name}", "true")
        self._fit_name()

    def _fit_name(self, *_):
        if not self._stretch or self.user_sized or self._fitting:
            return
        self._fitting = True
        others = sum(self.columnWidth(i) for i in range(1, len(self.columns)) if not self.isColumnHidden(i))
        self.setColumnWidth(0, max(self.NAME_MIN, self.viewport().width() - others - 1))
        self._fitting = False

    def required_width(self) -> int:
        """Largura para mostrar todas as colunas visíveis sem rolagem horizontal (Nome no mínimo)."""
        others = sum(self.columnWidth(i) for i in range(1, len(self.columns)) if not self.isColumnHidden(i))
        return others + self.NAME_MIN + self.verticalScrollBar().sizeHint().width() + 4

    def auto_widths(self) -> None:
        """Volta ao ajuste automático (larguras pelo conteúdo e Nome ocupando o espaço livre)."""
        self._fitting = True
        for i in range(1, len(self.columns)):
            if not self.isColumnHidden(i):
                self.resizeColumnToContents(i)
        self._fitting = False
        self.user_sized = False
        QSettings().setValue(f"usersized/{self.name}", "false")
        if self._stretch:
            self._fit_name()
        else:
            self.resizeColumnToContents(0)
        self.save_columns()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_name()
        self.empty.setGeometry(self.viewport().rect().adjusted(20, 40, -20, -20))

    def _update_empty(self) -> None:
        t = self.proxy.text
        show = bool(t) and self.proxy.rowCount() == 0
        if show:
            self.empty.setText(f"<p style='font-size:13pt'>Nenhum resultado para “{t}”</p>"
                               "<p>Tente outro nome, PID ou usuário.</p>")
            self.empty.setGeometry(self.viewport().rect().adjusted(20, 40, -20, -20))
            if not self.empty.isVisible():
                from . import anim
                self.empty.setVisible(True)
                anim.fade_in(self.empty)
        else:
            self.empty.setVisible(False)

    def save_columns(self) -> None:
        s = QSettings()
        s.setValue(f"cols/{self.name}", self.header().saveState())
        s.setValue(f"hidden/{self.name}", [c.key for i, c in enumerate(self.columns)
                                            if self.isColumnHidden(i)] or ["__none__"])

    def _header_menu(self, pos):
        m = QMenu(self)
        for i, c in enumerate(self.columns):
            if not c.optional:
                continue
            a = m.addAction(c.title.replace("\n", " "))
            a.setCheckable(True)
            a.setChecked(not self.isColumnHidden(i))
            a.toggled.connect(lambda on, i=i: (self.setColumnHidden(i, not on), self.save_columns()))
        m.addSeparator()
        m.addAction("Ajustar largura das colunas automaticamente").triggered.connect(self.auto_widths)
        m.exec(self.header().mapToGlobal(pos))

    def set_nodes(self, nodes: list[Node], expand_default: set[str] | None = None) -> None:
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        m, px = self.model_, self.proxy
        sel = {self._key(i) for i in self.selectionModel().selectedRows()}
        cur = self.currentIndex()
        cur_key = self._key(cur) if cur.isValid() else None
        vs, hs = self.verticalScrollBar().value(), self.horizontalScrollBar().value()
        self._nodes = nodes
        self.setUpdatesEnabled(False)
        m.set_nodes(self._sorted(nodes))
        if self._first and expand_default:
            self.expanded_keys |= expand_default
            self._first = False
        # Títulos de grupo ocupam a linha inteira (não são cortados pela coluna Nome)
        for r, n in enumerate(m.root.children):
            if n.kind == "group":
                pi = px.mapFromSource(m.index_of(n))
                if pi.isValid():
                    self.setFirstColumnSpanned(pi.row(), QModelIndex(), True)
        # Restaura só o que importa (expandidos e selecionados), sem varrer a árvore inteira.
        self.blockSignals(True)
        for k in list(self.expanded_keys):
            n = m.by_key.get(k)
            if n is not None and n.children:
                pi = px.mapFromSource(m.index_of(n))
                if pi.isValid():
                    self.setExpanded(pi, True)
        self.blockSignals(False)
        selection = QItemSelection()
        last_col = px.columnCount() - 1
        for k in sel:
            n = m.by_key.get(k)
            if n is None:
                continue
            pi = px.mapFromSource(m.index_of(n))
            if pi.isValid():
                selection.select(pi, pi.siblingAtColumn(last_col))
        sm = self.selectionModel()
        sm.blockSignals(True)
        if cur_key and cur_key in m.by_key:
            pi = px.mapFromSource(m.index_of(m.by_key[cur_key]))
            if pi.isValid():
                sm.setCurrentIndex(pi, QItemSelectionModel.NoUpdate)
        sm.select(selection, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        sm.blockSignals(False)
        self.verticalScrollBar().setValue(vs)
        self.horizontalScrollBar().setValue(hs)
        self.setUpdatesEnabled(True)
        self._update_empty()
        self.selectionChangedKeys.emit()

    def selected_nodes(self) -> list[Node]:
        return [self.model_.node(self.proxy.mapToSource(i)) for i in self.selectionModel().selectedRows()]

    def node_at(self, pos) -> Node | None:
        idx = self.indexAt(pos)
        return self.model_.node(self.proxy.mapToSource(idx)) if idx.isValid() else None

    def select_key(self, key: str) -> bool:
        n = self.model_.by_key.get(key)
        if n is None:
            return False
        idx = self.proxy.mapFromSource(self.model_.index_of(n))
        if not idx.isValid():
            return False
        p = idx.parent()
        while p.isValid():
            self.setExpanded(p, True)
            p = p.parent()
        self.setCurrentIndex(idx)
        self.scrollTo(idx, QAbstractItemView.PositionAtCenter)
        return True

    def set_filter(self, text: str) -> None:
        self.proxy.set_text(text)
        if text:
            self.expandAll()
        self._update_empty()
