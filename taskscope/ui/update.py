"""Atualizações pelo GitHub: verificação automática, faixa de aviso e diálogo de instalação."""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QObject, QProcess, QSettings, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QLabel, QProgressBar, QTextBrowser

from .. import __version__
from ..core import updater as U
from .kit import ScopeDialog, message

AUTO_INTERVAL = 6 * 3600        # no máximo uma consulta automática a cada 6 h
RECHECK_MS = 12 * 3600 * 1000   # com o app aberto por muito tempo, consulta de novo


def disabled_by_env() -> bool:
    return bool(os.environ.get("TASKSCOPE_NO_UPDATE"))


class UpdateManager(QObject):
    """Consulta o GitHub em segundo plano e avisa a janela."""
    found = Signal(object)          # Release mais nova
    up_to_date = Signal(object)     # Release atual (ou None)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False
        self.last_manual = False
        self.started = False
        self.latest: U.Release | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(RECHECK_MS)
        self.timer.timeout.connect(lambda: self.check(manual=False))

    # -------- preferências
    @staticmethod
    def auto_enabled() -> bool:
        return QSettings().value("update/auto", "true") == "true" and not disabled_by_env()

    @staticmethod
    def set_auto(on: bool) -> None:
        QSettings().setValue("update/auto", "true" if on else "false")

    @staticmethod
    def last_check() -> float:
        try:
            return float(QSettings().value("update/last_check", 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def skip(version: str) -> None:
        QSettings().setValue("update/skip", version)

    @staticmethod
    def skipped() -> str:
        return str(QSettings().value("update/skip", "") or "")

    # -------- consulta
    def start_auto(self) -> None:
        """Chamado na abertura: agenda a consulta automática (respeitando o intervalo)."""
        if self.started or not self.auto_enabled():
            return
        self.started = True
        wait = max(0.0, AUTO_INTERVAL - (time.time() - self.last_check()))
        QTimer.singleShot(int(min(wait, AUTO_INTERVAL) * 1000) + 8000, lambda: self.check(manual=False))
        self.timer.start()

    def check(self, manual: bool = True) -> None:
        if self.busy or (not manual and not self.auto_enabled()):
            return
        self.busy = True
        self.last_manual = manual

        def run():
            try:
                rel = U.fetch_latest()
            except U.UpdateError as e:
                self.busy = False
                if manual:
                    self.failed.emit(str(e))
                return
            except Exception as e:      # nunca derruba o app por causa da verificação
                self.busy = False
                if manual:
                    self.failed.emit(f"Erro inesperado: {e}")
                return
            QSettings().setValue("update/last_check", time.time())
            self.latest = rel
            self.busy = False
            if U.is_newer(rel.tag):
                if manual or rel.version != self.skipped():
                    self.found.emit(rel)
            elif manual:
                self.up_to_date.emit(rel)
        threading.Thread(target=run, name="taskscope-update", daemon=True).start()


    def pending(self) -> U.Release | None:
        """Atualização já encontrada e não pulada (para a janela recriada ao trocar de tema)."""
        rel = self.latest
        if rel is not None and U.is_newer(rel.tag) and rel.version != self.skipped():
            return rel
        return None


_manager: UpdateManager | None = None


def manager() -> UpdateManager:
    """Um só verificador por processo (a janela é recriada ao trocar de tema)."""
    global _manager
    if _manager is None:
        _manager = UpdateManager()
    return _manager


class _Downloader(QObject):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, rel: U.Release):
        super().__init__()
        self.rel = rel
        self.cancel = False

    def start(self) -> None:
        def run():
            try:
                path = U.download_and_install(self.rel, lambda d, t: self.progress.emit(d, t),
                                              lambda: self.cancel)
            except U.UpdateError as e:
                self.failed.emit(str(e))
            except OSError as e:
                self.failed.emit(f"Não foi possível gravar o arquivo: {e.strerror or e}")
            else:
                self.done.emit(path)
        threading.Thread(target=run, name="taskscope-download", daemon=True).start()


def _mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f}".replace(".", ",") + " MB"


class UpdateDialog(ScopeDialog):
    """Novidades da versão e instalação (AppImage) ou link para o download."""

    def __init__(self, parent, rel: U.Release, manager: UpdateManager | None = None):
        super().__init__("Atualização disponível",
                         f"TaskScope {rel.version} já está no GitHub. Você usa a versão {U.current_version()}.",
                         parent, 560)
        self.rel = rel
        self.manager = manager
        self.dl: _Downloader | None = None
        self.installed = ""
        cap = QLabel("Novidades")
        cap.setObjectName("SectionLabel")
        self.body.addWidget(cap)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(rel.notes.strip() or "_Sem notas para esta versão._")
        notes.setMinimumHeight(240)
        self.body.addWidget(notes, 1)
        self.status = QLabel("")
        self.status.setProperty("kind", "dim")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.hide()
        self.body.addWidget(self.bar)

        self.skip_btn = self.add_button("Pular esta versão", "", self._skip)
        self.footer.insertWidget(0, self.skip_btn)       # à esquerda, como no Discover
        self.footer.insertStretch(1, 1)
        self.later_btn = self.add_button("Depois", "cancel", self._later)
        self.page_btn = self.add_button("Ver no GitHub", "", self._open_page)
        if U.can_self_update(rel):
            size = f" ({_mb(rel.asset_size)})" if rel.asset_size else ""
            self.status.setText(f"O AppImage será baixado{size} e substituído no mesmo lugar:\n"
                                f"{U.appimage_path()}")
            self.go = self.add_button("Atualizar agora", "blue", self._install)
        else:
            if U.appimage_path() and rel.asset_url:
                self.status.setText("Sem permissão para gravar na pasta do AppImage: baixe a nova versão "
                                    "pelo GitHub.")
            elif not rel.asset_url:
                self.status.setText("Esta versão não traz um AppImage para a sua arquitetura.")
            else:
                self.status.setText("Instalação feita a partir do código-fonte: atualize com git pull "
                                    "ou baixe o AppImage pelo GitHub.")
            self.go = self.add_button("Baixar", "blue", self._download_page)
        self.go.setDefault(True)

    # -------- ações
    def _skip(self) -> None:
        UpdateManager.skip(self.rel.version)
        self.reject()

    def _later(self) -> None:
        if self.dl is not None:
            self.dl.cancel = True
        self.reject()

    def _open_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.rel.page))

    def _download_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.rel.asset_url or self.rel.page))
        self.accept()

    def _install(self) -> None:
        if self.installed:
            self._restart()
            return
        self.go.setEnabled(False)
        self.skip_btn.setEnabled(False)
        self.later_btn.setText("Cancelar")
        self.bar.setRange(0, 0)
        self.bar.show()
        self.status.setText("Baixando…")
        self.dl = _Downloader(self.rel)
        self.dl.progress.connect(self._progress)
        self.dl.done.connect(self._done)
        self.dl.failed.connect(self._failed)
        self.dl.start()

    def _progress(self, done: int, total: int) -> None:
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))
            self.status.setText(f"Baixando… {_mb(done)} de {_mb(total)}")
        else:
            self.status.setText(f"Baixando… {_mb(done)}")

    def _done(self, path: str) -> None:
        self.dl = None
        self.installed = path
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.status.setText(f"TaskScope {self.rel.version} instalado. Reinicie para usar a nova versão.")
        self.later_btn.setText("Reiniciar depois")
        self.go.setText("Reiniciar agora")
        self.go.setEnabled(True)

    def _failed(self, msg: str) -> None:
        self.dl = None
        self.bar.hide()
        self.go.setEnabled(True)
        self.skip_btn.setEnabled(True)
        self.later_btn.setText("Depois")
        if msg != "Download cancelado.":
            self.status.setText(f"Não foi possível atualizar: {msg}")

    def _restart(self) -> None:
        if QProcess.startDetached(self.installed, []):
            self.accept()
            win = self.parent()
            if win is not None:
                win.close()
            QApplication.quit()
        else:
            message(self, "Não foi possível abrir a nova versão. Abra o TaskScope de novo manualmente.",
                    kind="warn")

    def reject(self) -> None:
        if self.dl is not None:
            self.dl.cancel = True
        super().reject()


def show_update_dialog(parent, rel: U.Release, manager: UpdateManager | None = None) -> None:
    UpdateDialog(parent, rel, manager).exec()
