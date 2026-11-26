"""Gráficos de histórico no estilo do Gerenciador de Tarefas (60 segundos, grade, área preenchida)."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme as T


class Series:
    def __init__(self, color: str, n: int = 60, dashed: bool = False):
        self.color = QColor(color)
        self.data: deque = deque([0.0] * n, maxlen=n)
        self.dashed = dashed

    def push(self, v: float) -> None:
        self.data.append(max(0.0, float(v or 0.0)))

    def resize(self, n: int) -> None:
        old = list(self.data)[-n:]
        self.data = deque([0.0] * (n - len(old)) + old, maxlen=n)


class Graph(QWidget):
    """max_value=None → escala automática (rede/disco)."""

    def __init__(self, color: str, max_value: float | None = 100.0, n: int = 60,
                 extra: list | None = None, grid: bool = True, parent=None):
        super().__init__(parent)
        self.series = [Series(color, n)] + [Series(c, n, dashed=True) for c in (extra or [])]
        self.max_value = max_value
        self.grid = grid
        self.top_label = ""
        self.scale_fmt = None
        self.fill = True
        self.min_scale = 0.0          # piso da escala automática (evita "borrão" com tráfego mínimo)
        self.line_width = 1.6
        self._scroll = 0
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(60)

    def push(self, *values) -> None:
        for s, v in zip(self.series, values):
            s.push(v)
        self._scroll = (self._scroll + 1) % 6
        self.update()

    def set_length(self, n: int) -> None:
        for s in self.series:
            s.resize(n)

    def current_max(self) -> float:
        if self.max_value:
            return self.max_value
        m = max((max(s.data) for s in self.series), default=0.0)
        # Arredonda para uma escala "bonita"
        nice = max(1024.0, self.min_scale)
        while nice < m:
            nice *= 2
        return nice

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        col = self.series[0].color
        p.fillRect(r, QColor(T.BG_PANEL))
        if self.grid:
            gc = QColor(col)
            gc.setAlpha(38)
            p.setPen(QPen(gc, 1))
            rows = 10
            for i in range(1, rows):
                y = r.top() + r.height() * i / rows
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            n = len(self.series[0].data)
            step = r.width() / 20
            off = (self._scroll / 6) * step if n else 0
            x = r.right() - off
            while x > r.left():
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
                x -= step
        mx = self.current_max() or 1.0
        for s in reversed(self.series):
            data = list(s.data)
            n = len(data)
            if n < 2:
                continue
            path = QPainterPath()
            for i, v in enumerate(data):
                x = r.left() + r.width() * i / (n - 1)
                y = r.bottom() - r.height() * min(v, mx) / mx
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            if self.fill and not s.dashed:
                area = QPainterPath(path)
                area.lineTo(r.right(), r.bottom())
                area.lineTo(r.left(), r.bottom())
                area.closeSubpath()
                fc = QColor(s.color)
                fc.setAlpha(self.__dict__.get("fill_alpha", 45))
                p.fillPath(area, fc)
            pen = QPen(s.color, self.line_width)
            if s.dashed:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawPath(path)
        bc = QColor(col)
        bc.setAlpha(150)
        p.setPen(QPen(bc, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.end()


class MiniGraph(Graph):
    def __init__(self, color: str, max_value: float | None = 100.0, extra=None, parent=None):
        super().__init__(color, max_value, 60, extra, grid=False, parent=parent)
        # Miniatura maior, linha mais grossa e uma série só: legível na lista lateral
        self.setFixedSize(86, 50)
        self.setMinimumHeight(50)
        self.line_width = 1.8
        self.fill_alpha = 70


class CoreGrid(QWidget):
    """Um gráfico por processador lógico."""

    def __init__(self, n: int, color: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QGridLayout
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        cols = 1
        while cols * cols < n:
            cols += 1
        self.graphs, self.labels = [], []
        from PySide6.QtWidgets import QLabel, QVBoxLayout
        for i in range(n):
            cell = QWidget()
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(1)
            lab = QLabel(f"CPU {i}")
            lab.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 9pt;")
            g = Graph(color, 100.0, 60)
            g.setMinimumHeight(30)
            cl.addWidget(lab)
            cl.addWidget(g, 1)
            lay.addWidget(cell, i // cols, i % cols)
            self.graphs.append(g)
            self.labels.append(lab)

    def push(self, values) -> None:
        for i, (g, v) in enumerate(zip(self.graphs, values)):
            g.push(v)
            self.labels[i].setText(f"CPU {i}   {v:.0f}%")

    def set_length(self, n: int) -> None:
        for g in self.graphs:
            g.set_length(n)


class Composition(QWidget):
    """Barra de composição da memória (em uso / modificada / em cache / livre)."""

    hovered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parts: list[tuple[float, str, str]] = []   # (fração, cor, legenda)
        self.setFixedHeight(42)
        self.setMouseTracking(True)

    def set_parts(self, parts) -> None:
        self.parts = parts
        self.update()

    def _rects(self):
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        x = r.left()
        for frac, color, tip in self.parts:
            w = r.width() * max(0.0, frac)
            yield QRectF(x, r.top(), w, r.height()), color, tip
            x += w

    def mouseMoveEvent(self, e):
        for rect, _c, tip in self._rects():
            if rect.contains(e.position()):
                self.setToolTip(tip)
                return

    def paintEvent(self, _e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.fillRect(r, QColor(T.BG_PANEL))
        for rect, color, _t in self._rects():
            c = QColor(color)
            p.fillRect(rect, c)
            p.setPen(QPen(QColor(T.C_MEM), 1))
            p.drawLine(rect.topRight(), rect.bottomRight())
        p.setPen(QPen(QColor(T.C_MEM), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.end()
