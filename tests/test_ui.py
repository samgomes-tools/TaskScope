"""Abre a janela em modo offscreen e exercita abas, menus e diálogos."""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("TASKSCOPE_NO_UPDATE", "1")    # sem consultar o GitHub nos testes
os.environ.setdefault("TASKSCOPE_NO_ANIM", "1")      # testes verificam o estado final, sem esperar animações
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def win():
    QCoreApplication.setOrganizationName("TaskScopeTest")
    QCoreApplication.setApplicationName("TaskScopeTest")
    app = QApplication.instance() or QApplication([])
    from taskscope.ui import icons, theme
    from taskscope.ui.window import MainWindow
    icons.setup_icon_theme()
    theme.install(app, "dark")
    w = MainWindow()
    w.show()
    for _ in range(3):
        w.on_snapshot(w.sampler.sample())
        time.sleep(0.2)
    yield w
    w.close()


def test_pages(win):
    for i in range(len(win.pages)):
        win.show_page(i)
        win.on_snapshot(win.sampler.sample())
    assert win.processes.view.model_.rowCount() == 3          # 3 grupos


def test_search_filter(win):
    win.show_page(4)
    win.on_snapshot(win.sampler.sample())
    win.search.setText(str(os.getpid()))
    assert win.details.view.proxy.rowCount() == 1
    win.search.setText("")
    assert win.details.view.proxy.rowCount() > 5


def test_process_menu_and_dialogs(win):
    from taskscope.ui.common import process_menu
    from taskscope.ui.dialogs import AffinityDialog, ProcessProperties
    m = process_menu(win, [os.getpid()], os.getpid(), "pytest")
    texts = [a.text() for a in m.actions()]
    assert "Finalizar tarefa" in texts and "Propriedades" in texts
    d = ProcessProperties(os.getpid(), win)
    assert d.windowTitle().endswith(str(os.getpid()))
    a = AffinityDialog([os.getpid()], "pytest", win)
    assert len(a.boxes) == os.cpu_count()


def test_goto_details_selects(win):
    win.goto_details(os.getpid())
    sel = win.details.view.currentIndex()
    assert sel.isValid()
    assert win.details.view.model_.node(win.details.view.proxy.mapToSource(sel)).pids == [os.getpid()]


def test_menu_open_freezes_list(win, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMenu
    win.show_page(0)
    calls = []
    monkeypatch.setattr(win.processes, "update_snapshot", lambda s: calls.append(1))
    monkeypatch.setattr(QApplication, "activePopupWidget", staticmethod(lambda: QMenu()))
    win.on_snapshot(win.sampler.sample())
    assert calls == []


def test_user_can_resize_name_column(win):
    from PySide6.QtCore import QSettings
    win.show_page(0)
    v = win.processes.view
    v.auto_widths()
    v.header().resizeSection(0, 333)                 # usuário arrasta a divisória
    assert v.user_sized
    win.on_snapshot(win.sampler.sample())
    win.resize(win.width() + 120, win.height())
    QApplication.processEvents()
    assert v.columnWidth(0) == 333
    v.header().resizeSection(7, 150)                 # outra coluna também mantém o valor
    win.on_snapshot(win.sampler.sample())
    assert v.columnWidth(7) == 150 and v.columnWidth(0) == 333
    v.auto_widths()
    assert not v.user_sized


def test_sort_by_header_click(win):
    from PySide6.QtCore import Qt
    win.show_page(4)
    v = win.details.view
    col = [c.key for c in v.columns].index("pid")
    v.sortByColumn(col, Qt.DescendingOrder)
    win.on_snapshot(win.sampler.sample())
    pids = [v.model_.node(v.proxy.mapToSource(v.proxy.index(r, 0))).values["pid"]
            for r in range(min(20, v.proxy.rowCount()))]
    assert pids == sorted(pids, reverse=True)


def test_side_panel_hidden_by_default():
    from PySide6.QtCore import QSettings
    from taskscope.ui.window import MainWindow
    s = QSettings()
    s.remove("sidepanel/processes")
    s.remove("sidepanel/details")
    w = MainWindow()
    w.resize(1600, 900)
    w.show()
    QApplication.processEvents()
    assert not w.processes.side_btn.isChecked() and not w.processes.side.isVisible()
    assert not w.details.side_btn.isChecked() and not w.details.side.isVisible()
    w.processes.side_btn.setChecked(True)          # o usuário abre durante a sessão
    QApplication.processEvents()
    assert w.processes.side.isVisible()
    w.close()
    w2 = MainWindow()                              # ao abrir de novo, volta recolhido
    w2.resize(1600, 900)
    w2.show()
    QApplication.processEvents()
    assert not w2.processes.side_btn.isChecked() and not w2.processes.side.isVisible()
    w2.close()


def test_diagnostics_dialog(win):
    from taskscope.ui.dialogs import DiagnosticsDialog
    rep = win.check_diagnostics()
    assert rep is not None
    d = DiagnosticsDialog(rep, win)
    d._copy_all()
    assert "Diagnóstico" in QApplication.clipboard().text()
