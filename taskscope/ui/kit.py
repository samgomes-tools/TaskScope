"""Componentes no estilo do DiskScope: botão, diálogo base e mensagens (sem QMessageBox)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)


def btn(text: str, kind: str = "", slot=None, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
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
    """Diálogo com cabeçalho em gradiente, corpo com margens de 22 px e rodapé à direita."""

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
        t = QLabel(title.upper())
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

    def add_cancel(self, text: str = "CANCELAR") -> QPushButton:
        return self.add_button(text, "cancel", self.reject)


_ICONS = {
    "info": ("ⓘ", "#66c0f4", "#1d3550"),
    "warn": ("⚠", "#ffcf6b", "#3a2f1c"),
    "error": ("✕", "#ff6b6b", "#3d1e22"),
    "ok": ("✓", "#a4d007", "#1f3a20"),
    "question": ("?", "#66c0f4", "#1d3550"),
}


class MessageDialog(ScopeDialog):
    def __init__(self, parent, kind: str, title: str, text: str, detail: str = "",
                 ok_text: str = "OK", ok_kind: str = "blue", cancel: bool = False,
                 check: str = "", danger_text: str = "", type_to_confirm: str = ""):
        super().__init__(title, "", parent, 480)
        row = QHBoxLayout()
        row.setSpacing(16)
        glyph, fg, bg = _ICONS.get(kind, _ICONS["info"])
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
        lab.setStyleSheet("color: #ffffff; font-size: 10.5pt;")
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
        self.ok = self.add_button(ok_text.upper(), ok_kind, self.accept)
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
