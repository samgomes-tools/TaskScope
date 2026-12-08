"""Componentes no estilo do KDE (Breeze): botão, diálogo base e mensagens (sem QMessageBox)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from . import theme as T


# Glifo no início do texto → ícone vetorial (e cor) no lugar do caractere
GLYPHS = {"▶": ("play", ""), "✕": ("end", "neg"), "◐": ("leaf", ""), "▥": ("sidebar", ""),
          "◔": ("lock", ""), "⎋": ("logout", ""), "＋": ("plus", ""), "⏻": ("startup", ""),
          "■": ("stop", ""), "⟳": ("refresh", ""), "☰": ("details", ""), "⏸": ("pause", ""),
          "⇅": ("prio", ""), "▦": ("chip", ""), "▤": ("folder", ""), "ⓘ": ("info", ""), "✓": ("check", "pos")}


class Button(QPushButton):
    """Botão que troca o glifo do início do texto ("▶  Iniciar") por um ícone no padrão do KDE."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self._compact = False
        self._auto_tip = False
        self.setText(text)

    def setText(self, text: str) -> None:       # noqa: N802 (API do Qt)
        head, sep, rest = text.partition("  ")
        if sep and head in GLYPHS:
            name, role = GLYPHS[head]
            self.setProperty("icon_name", name)
            self.setProperty("icon_role", role)
            self.refresh_icon()
            text = rest
        self._full = text
        if self._compact:
            if self._auto_tip or not self.toolTip():
                super().setToolTip(text)
                self._auto_tip = True
            text = ""
        super().setText(text)

    def full_text(self) -> str:
        return self._full

    def set_compact(self, on: bool) -> None:
        """Só o ícone (o texto vira dica), para cabeçalhos estreitos."""
        if on == self._compact:
            return
        self._compact = on
        if not on and self._auto_tip:
            super().setToolTip("")
            self._auto_tip = False
        self.setText(self._full)

    def setToolTip(self, tip: str) -> None:     # noqa: N802
        self._auto_tip = False
        super().setToolTip(tip)

    def refresh_icon(self) -> None:
        from . import icons
        name = self.property("icon_name")
        if not name:
            return
        kind = self.property("kind") or ""
        role = self.property("icon_role") or ""
        if kind == "danger":
            color = "#ffffff"
        elif kind in ("green", "blue"):
            color = T.ON_ACCENT
        else:
            color = {"neg": T.ERROR, "pos": T.GREEN}.get(role, T.TEXT)
        self.setIcon(icons.icon(name, color, 16))


def btn(text: str, kind: str = "", slot=None, tip: str = "") -> QPushButton:
    b = Button(text)
    if kind:
        b.setProperty("kind", kind)
        b.refresh_icon()
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(slot)
    return b


def repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


def clear_layout(lay) -> None:
    """Remove widgets sem deixá-los sobrepostos por um instante."""
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            clear_layout(it.layout())


class ScopeDialog(QDialog):
    """Diálogo com cabeçalho, corpo com margens de 22 px e rodapé à direita."""

    def __init__(self, title: str, subtitle: str = "", parent=None, width: int = 520):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QFrame()
        head.setObjectName("DlgHead")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(22, 16, 22, 14)
        hl.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("DlgTitle")
        hl.addWidget(t)
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("DlgSub")
        self.subtitle.setWordWrap(True)
        self.subtitle.setVisible(bool(subtitle))
        hl.addWidget(self.subtitle)
        outer.addWidget(head)
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(22, 18, 22, 18)
        self.body.setSpacing(10)
        outer.addWidget(body, 1)
        foot = QFrame()
        foot.setObjectName("DlgFoot")
        self.footer = QHBoxLayout(foot)
        self.footer.setContentsMargins(22, 12, 22, 12)
        self.footer.setSpacing(8)
        self.footer.addStretch(1)
        outer.addWidget(foot)

    def add_button(self, text: str, kind: str = "", slot=None) -> QPushButton:
        b = btn(text, kind, slot)
        self.footer.addWidget(b)
        return b

    def add_cancel(self, text: str = "Cancelar") -> QPushButton:
        return self.add_button(text, "cancel", self.reject)


def _icon_style(kind: str) -> tuple[str, str, str]:
    """Glifo, cor e fundo do ícone do diálogo (cores de informação/aviso/erro do KDE)."""
    glyph, fg = {"info": ("i", T.ACCENT), "warn": ("!", T.WARN), "error": ("✕", T.ERROR),
                 "ok": ("✓", T.GREEN), "question": ("?", T.ACCENT)}.get(kind, ("i", T.ACCENT))
    return glyph, fg, T.rgba(fg, 0.15)


class MessageDialog(ScopeDialog):
    def __init__(self, parent, kind: str, title: str, text: str, detail: str = "",
                 ok_text: str = "OK", ok_kind: str = "blue", cancel: bool = False,
                 check: str = "", danger_text: str = "", type_to_confirm: str = ""):
        super().__init__(title, "", parent, 480)
        row = QHBoxLayout()
        row.setSpacing(16)
        glyph, fg, bg = _icon_style(kind)
        ic = QLabel(glyph)
        ic.setObjectName("DlgIcon")
        ic.setFixedSize(44, 44)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background: {bg}; color: {fg}; border: 2px solid {fg};")
        row.addWidget(ic, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(8)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setObjectName("DlgText")
        col.addWidget(lab)
        if danger_text:
            d = QLabel(danger_text)
            d.setObjectName("DangerText")
            d.setWordWrap(True)
            col.addWidget(d)
        if detail:
            dl = QLabel(detail)
            dl.setWordWrap(True)
            dl.setProperty("kind", "dim")
            dl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            col.addWidget(dl)
        row.addLayout(col, 1)
        self.body.addLayout(row)
        if cancel:
            self.add_cancel()
        self.ok = self.add_button(ok_text, ok_kind, self.accept)
        self.ok.setDefault(True)
        self.check = None
        self.typed = None
        if check:
            self.check = QCheckBox(check)
            self.check.setObjectName("DangerCheck")
            self.body.addWidget(self.check)
            self.ok.setEnabled(False)
            self.check.toggled.connect(self.ok.setEnabled)
        if type_to_confirm:
            hint = QLabel(f"Digite <b>{type_to_confirm}</b> para confirmar:")
            hint.setObjectName("DangerText")
            self.body.addWidget(hint)
            self.typed = QLineEdit()
            self.body.addWidget(self.typed)
            self.ok.setEnabled(False)
            self.typed.textChanged.connect(lambda t: self.ok.setEnabled(t.strip() == type_to_confirm))


def message(parent, text: str, title: str = "TaskScope", kind: str = "info", detail: str = "") -> None:
    MessageDialog(parent, kind, title, text, detail).exec()


def ask(parent, title: str, text: str, ok_text: str = "Confirmar", danger: bool = False,
        danger_text: str = "", check: str = "", type_to_confirm: str = "") -> bool:
    d = MessageDialog(parent, "warn" if danger else "question", title, text,
                      ok_text=ok_text, ok_kind="danger" if danger else "green", cancel=True,
                      check=check, danger_text=danger_text, type_to_confirm=type_to_confirm)
    return d.exec() == QDialog.Accepted
