"""Animações no ritmo do Plasma 6 (durações do Kirigami.Units, escaladas pela velocidade do KDE).

O Plasma guarda a velocidade das animações em ~/.config/kdeglobals → [KDE] AnimationDurationFactor
(0 = animações desligadas, 1 = normal, valores maiores = mais lentas). O TaskScope respeita esse valor
e também tem a própria opção "Animações" nas Configurações.
"""
from __future__ import annotations

import configparser
import os

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QStackedWidget, QWidget

# Kirigami.Units (Plasma 6), em milissegundos
VERY_SHORT, SHORT, LONG, VERY_LONG = 50, 100, 200, 400

ENABLED = True          # opção "Animações" das Configurações
_factor: float | None = None
_keep: list = []        # mantém vivas as animações sem pai até terminarem


def kde_factor() -> float:
    """AnimationDurationFactor do Plasma (1.0 quando não há KDE)."""
    global _factor
    if _factor is None:
        _factor = 1.0
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        path = os.path.join(base, "kdeglobals")
        if os.path.isfile(path):
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(path, encoding="utf-8")
                if cp.has_option("KDE", "AnimationDurationFactor"):
                    _factor = max(0.0, float(cp.get("KDE", "AnimationDurationFactor")))
            except (configparser.Error, ValueError, OSError):
                pass
    return _factor


def ms(base: int) -> int:
    """Duração efetiva (0 = sem animação)."""
    if not ENABLED or os.environ.get("TASKSCOPE_NO_ANIM"):
        return 0
    return int(base * kde_factor())


def _run(anim, owner: QWidget | None = None) -> None:
    if owner is None:
        _keep.append(anim)
        anim.finished.connect(lambda: _keep.remove(anim) if anim in _keep else None)
    anim.start()


# ------------------------------------------------------------------ transição de páginas
class _PageOverlay(QWidget):
    """Desenha a página antiga sumindo e a nova entrando (deslize curto + esmaecimento)."""

    def __init__(self, parent, old, new, dx: int):
        super().__init__(parent)
        self.old, self.new, self.dx, self.t = old, new, dx, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _e):
        p = QPainter(self)
        if self.old is not None:
            p.setOpacity(1.0 - self.t)
            p.drawPixmap(QPointF(-self.dx * 0.35 * self.t, 0), self.old)
        p.setOpacity(self.t)
        p.drawPixmap(QPointF(self.dx * (1.0 - self.t), 0), self.new)
        p.end()


class AnimatedStack(QStackedWidget):
    """QStackedWidget com a transição de página do Kirigami (Plasma 6)."""

    def __init__(self, parent=None, dx: int = 28):
        super().__init__(parent)
        self.dx = dx
        self._overlay = None

    def set_index(self, i: int, prepare=None) -> None:
        if i == self.currentIndex():
            if prepare:
                prepare()
            return
        d = ms(LONG)
        old_w = self.currentWidget()
        if not d or not self.isVisible() or old_w is None or self.width() < 10:
            self.setCurrentIndex(i)
            if prepare:
                prepare()
            return
        self._finish()
        old = old_w.grab()
        self.setCurrentIndex(i)
        if prepare:
            prepare()
        new_w = self.currentWidget()
        new_w.resize(self.size())
        from PySide6.QtCore import QCoreApplication, QEvent
        for _ in range(3):           # layouts aninhados: cada passada resolve um nível
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        new = new_w.grab()
        ov = _PageOverlay(self, old, new, self.dx)
        ov.setGeometry(self.rect())
        ov.show()
        ov.raise_()
        self._overlay = ov
        a = QVariantAnimation(ov)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(d)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(lambda v: (setattr(ov, "t", float(v)), ov.update()))
        a.finished.connect(self._finish)
        a.start()

    def _finish(self) -> None:
        if self._overlay is not None:
            self._overlay.hide()
            self._overlay.deleteLater()
            self._overlay = None


# ------------------------------------------------------------------ destaque deslizante (barra lateral)
class SlidingHighlight(QFrame):
    """Fundo do item ativo que desliza até o item escolhido, como nas barras laterais do Kirigami."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("NavHighlight")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.target: QWidget | None = None
        self.anim = QPropertyAnimation(self, b"geometry", self)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.hide()

    def move_to(self, w: QWidget | None, animate: bool = True) -> None:
        self.target = w
        if w is None or not w.isVisible():
            self.hide()
            return
        rect = w.geometry()
        d = ms(LONG)
        self.lower()
        if not animate or not d or not self.isVisible():
            self.anim.stop()
            self.setGeometry(rect)
            self.show()
            return
        self.anim.stop()
        self.anim.setDuration(d)
        self.anim.setStartValue(self.geometry())
        self.anim.setEndValue(rect)
        self.anim.start()

    def sync(self) -> None:
        """Reposiciona sem animar (depois de redimensionar)."""
        if self.target is not None and self.anim.state() != QPropertyAnimation.Running:
            self.move_to(self.target, animate=False)


# ------------------------------------------------------------------ painéis que deslizam
class _SlidePlaceholder(QWidget):
    """Ocupa o lugar do painel durante a animação, desenhando uma imagem dele (sem refazer o layout)."""

    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        self.pm = pixmap
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pm)
        p.end()


def _find_layout(lay, w):
    if lay is None:
        return None
    for i in range(lay.count()):
        it = lay.itemAt(i)
        if it.widget() is w:
            return lay
        sub = _find_layout(it.layout(), w)
        if sub is not None:
            return sub
    return None


def slide_width(w: QWidget, show: bool, width: int) -> None:
    """Abre/fecha um painel lateral deslizando (como as gavetas do Kirigami)."""
    d = ms(LONG)
    st = getattr(w, "_slide", None)
    if st is not None:
        if st["show"] == show:
            return                                   # já está indo para lá
        st["anim"].stop()
        st["finish"]()
    par = w.parentWidget()
    if not d or par is None or not par.isVisible():
        w.setFixedWidth(width)
        w.setVisible(show)
        return
    if show == w.isVisible():
        return
    lay = _find_layout(par.layout(), w)
    if lay is None:
        w.setFixedWidth(width)
        w.setVisible(show)
        return
    w.setFixedWidth(width)
    h = par.height() if not w.isVisible() else w.height()
    w.resize(width, h)
    pm = w.grab()
    ph = _SlidePlaceholder(pm, par)
    ph.setFixedWidth(0 if show else width)
    ph.setMinimumHeight(0)
    lay.insertWidget(lay.indexOf(w), ph)
    w.hide()
    a = QPropertyAnimation(ph, b"maximumWidth", ph)
    a.setDuration(d)
    a.setStartValue(0 if show else width)
    a.setEndValue(width if show else 0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.valueChanged.connect(lambda v: ph.setMinimumWidth(int(v)))

    def finish():
        lay.removeWidget(ph)
        ph.hide()
        ph.deleteLater()
        w.setVisible(show)
        w._slide = None
    a.finished.connect(finish)
    w._slide = {"show": show, "anim": a, "finish": finish}
    a.start()


def slide_height(w: QWidget, show: bool) -> None:
    """Mostra/esconde uma faixa (KMessageWidget) animando a altura."""
    d = ms(LONG)
    old = getattr(w, "_slide_anim", None)
    target = w.sizeHint().height()
    running = old is not None and old.state() == QPropertyAnimation.Running
    if running and old.endValue() == (target if show else 0):
        return
    if running:
        old.stop()
    if not d or not w.parentWidget() or not w.parentWidget().isVisible():
        w.setMaximumHeight(16777215)
        w.setVisible(show)
        return
    if show == w.isVisible() and (not show or w.maximumHeight() >= target):
        return
    start = w.height() if w.isVisible() else 0
    w.setMaximumHeight(start)
    w.show()
    a = QPropertyAnimation(w, b"maximumHeight", w)
    a.setDuration(d)
    a.setStartValue(start)
    a.setEndValue(target if show else 0)
    a.setEasingCurve(QEasingCurve.OutCubic)

    def done():
        w.setMaximumHeight(16777215)
        if not show:
            w.hide()
    a.finished.connect(done)
    w._slide_anim = a
    a.start()


def set_bar(bar, value: int) -> None:
    """Barra de uso que corre suavemente até o novo valor."""
    d = ms(VERY_LONG)
    a = getattr(bar, "_value_anim", None)
    if not d or not bar.isVisible():
        if a is not None:
            a.stop()
        bar.setValue(value)
        return
    if a is None:
        a = QPropertyAnimation(bar, b"value", bar)
        a.setEasingCurve(QEasingCurve.OutCubic)
        bar._value_anim = a
    if a.endValue() == value and a.state() == QPropertyAnimation.Running:
        return
    a.stop()
    a.setDuration(d)
    a.setStartValue(bar.value())
    a.setEndValue(value)
    a.start()


def fade_in(w: QWidget, duration: int = LONG) -> None:
    """Esmaece um widget ao aparecer (ex.: estado vazio)."""
    d = ms(duration)
    if not d:
        return
    from PySide6.QtWidgets import QGraphicsOpacityEffect
    eff = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", w)
    a.setDuration(d)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: w.setGraphicsEffect(None))
    a.start()


__all__ = ["AnimatedStack", "SlidingHighlight", "slide_width", "slide_height", "set_bar", "fade_in",
           "ms", "SHORT", "LONG", "VERY_LONG", "VERY_SHORT", "QRect", "QPoint", "QTimer"]
